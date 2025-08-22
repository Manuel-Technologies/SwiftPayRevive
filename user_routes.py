from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify, make_response
from app import db
from models import User, Transaction, OTP, BankAccount
from utils import (format_currency, validate_account_number, generate_transaction_reference, 
                  calculate_transaction_fee, log_user_activity, get_nigerian_banks, safe_float_conversion)
from fraud_detection import fraud_service
from sms_service import sms_service
from email_service import email_service
from pdf_service import pdf_service
from bank_service import bank_service
from security_middleware import rate_limit, require_csrf
from logging_config import log_transaction, log_security_event
from datetime import datetime, timedelta
import logging
import random
import string

user_bp = Blueprint('user', __name__)
logger = logging.getLogger(__name__)

def generate_otp():
    """Generate a 6-digit OTP"""
    return ''.join(random.choices(string.digits, k=6))

def require_login(f):
    """Decorator to require user login"""
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to access this page', 'error')
            return redirect(url_for('auth.login'))
        
        # Check if user still exists and is not suspended
        user = User.query.get(session['user_id'])
        if not user or user.is_suspended or user.is_account_locked():
            session.clear()
            flash('Your account has been suspended or locked. Please contact support.', 'error')
            return redirect(url_for('auth.login'))
        
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

@user_bp.route('/dashboard')
@require_login
def dashboard():
    user = User.query.get(session['user_id'])
    
    # Get recent transactions
    recent_transactions = user.get_transaction_history(limit=5)
    
    # Calculate statistics
    from utils import calculate_referral_earnings
    referral_earnings = calculate_referral_earnings(user.id)
    
    # Get monthly transaction summary
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    monthly_sent = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.from_user_id == user.id,
        Transaction.status == 'completed',
        Transaction.created_at >= thirty_days_ago
    ).scalar() or 0
    
    monthly_received = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.to_user_id == user.id,
        Transaction.status == 'completed',
        Transaction.created_at >= thirty_days_ago
    ).scalar() or 0
    
    return render_template('user/dashboard.html',
                         user=user,
                         recent_transactions=recent_transactions,
                         referral_earnings=referral_earnings,
                         monthly_sent=monthly_sent,
                         monthly_received=monthly_received,
                         format_currency=format_currency)

@user_bp.route('/transfer', methods=['GET', 'POST'])
@require_login
@require_csrf
@rate_limit(max_requests=20, window=3600, per='user')  # 20 transfers per hour
def transfer():
    if request.method == 'POST':
        user = User.query.get(session['user_id'])
        account_number = request.form.get('account_number', '').strip()
        amount = safe_float_conversion(request.form.get('amount'))
        description = request.form.get('description', '').strip()
        
        # Validation
        if not validate_account_number(account_number):
            flash('Invalid account number format', 'error')
            return render_template('user/transfer.html', user=user)
        
        if amount <= 0:
            flash('Amount must be greater than 0', 'error')
            return render_template('user/transfer.html', user=user)
        
        if amount > 500000:  # Maximum transaction limit
            flash('Maximum transfer limit is ₦500,000', 'error')
            return render_template('user/transfer.html', user=user)
        
        # Calculate fees
        transaction_fee = calculate_transaction_fee(amount, 'transfer')
        total_amount = amount + transaction_fee
        
        if total_amount > user.balance:
            flash(f'Insufficient balance. Amount + Fee: {format_currency(total_amount)}', 'error')
            return render_template('user/transfer.html', user=user)
        
        # Find recipient
        recipient = User.query.filter_by(account_number=account_number).first()
        if not recipient:
            flash('Recipient account not found', 'error')
            return render_template('user/transfer.html', user=user)
        
        if recipient.id == user.id:
            flash('Cannot transfer to your own account', 'error')
            return render_template('user/transfer.html', user=user)
        
        # Fraud detection
        risk_assessment = fraud_service.assess_transaction_risk(
            user, amount, 'transfer', recipient.id
        )
        
        if risk_assessment['blocked']:
            flash('Transaction blocked due to security concerns. Please contact support.', 'error')
            log_security_event('transaction_blocked', user_id=user.id, 
                             details=f'Amount: ₦{amount:,.2f}, Risk Score: {risk_assessment["risk_score"]}')
            return render_template('user/transfer.html', user=user)
        
        if risk_assessment['requires_review']:
            flash('Transaction flagged for review. It will be processed after verification.', 'warning')
            # Create pending transaction for admin review
            transaction = Transaction()
            transaction.from_user_id = user.id
            transaction.to_user_id = recipient.id
            transaction.amount = amount
            transaction.fees = transaction_fee
            transaction.transaction_type = 'transfer'
            transaction.status = 'pending'
            transaction.description = description
            transaction.reference = generate_transaction_reference()
            transaction.risk_score = risk_assessment['risk_score']
            transaction.risk_level = risk_assessment['risk_level']
            transaction.requires_review = True
            transaction.is_flagged = True
            transaction.flagged_reason = ', '.join(risk_assessment['risk_factors'])
            
            db.session.add(transaction)
            db.session.commit()
            
            log_transaction(user.id, 'transfer', amount, 'flagged_for_review', 
                          f'To: {recipient.username}, Risk: {risk_assessment["risk_level"]}')
            
            return render_template('user/transfer.html', user=user)
        
        # Generate OTP for verification
        otp_code = generate_otp()
        
        # Delete any existing unused OTPs for this user
        OTP.query.filter_by(user_id=user.id, is_used=False).delete()
        
        # Create new OTP
        otp = OTP()
        otp.user_id = user.id
        otp.otp_code = otp_code
        otp.purpose = 'transfer'
        otp.recipient_account = account_number
        otp.amount = amount
        otp.expires_at = datetime.utcnow() + timedelta(minutes=10)
        db.session.add(otp)
        
        # Create pending transaction
        transaction = Transaction()
        transaction.from_user_id = user.id
        transaction.to_user_id = recipient.id
        transaction.amount = amount
        transaction.fees = transaction_fee
        transaction.transaction_type = 'transfer'
        transaction.status = 'pending'
        transaction.description = description
        transaction.reference = generate_transaction_reference()
        transaction.risk_score = risk_assessment['risk_score']
        transaction.risk_level = risk_assessment['risk_level']
        
        db.session.add(transaction)
        db.session.commit()
        
        # Store transfer details in session
        session['pending_transfer'] = {
            'transaction_id': transaction.id,
            'otp_id': otp.id,
            'recipient_name': recipient.username,
            'amount': amount,
            'fees': transaction_fee,
            'total_amount': total_amount,
            'account_number': account_number,
            'description': description
        }
        
        # Send OTP via SMS
        if user.phone_number:
            sms_sent = sms_service.send_otp(user.phone_number, otp_code, 'transfer verification')
            if sms_sent:
                flash('OTP sent to your registered phone number. Please verify to complete the transfer.', 'info')
            else:
                flash('Failed to send OTP. Please try again or contact support.', 'error')
                return render_template('user/transfer.html', user=user)
        else:
            flash('Please update your phone number to receive OTP for transfers.', 'error')
            return render_template('user/transfer.html', user=user)
        
        log_security_event('otp_generated', user_id=user.id, details=f'Transfer OTP for ₦{amount:,.2f}')
        
        return redirect(url_for('user.verify_transfer_otp'))
    
    user = User.query.get(session['user_id'])
    return render_template('user/transfer.html', user=user)

@user_bp.route('/verify_transfer_otp', methods=['GET', 'POST'])
@require_login
@require_csrf
def verify_transfer_otp():
    if 'pending_transfer' not in session:
        flash('No pending transfer found. Please start a new transfer.', 'error')
        return redirect(url_for('user.transfer'))
    
    if request.method == 'POST':
        otp_code = request.form.get('otp_code', '').strip()
        transfer_data = session['pending_transfer']
        
        if not otp_code or len(otp_code) != 6:
            flash('Please enter a valid 6-digit OTP', 'error')
            return render_template('user/transfer_otp.html', **transfer_data)
        
        # Find and verify OTP
        otp = OTP.query.get(transfer_data['otp_id'])
        if not otp or not otp.is_valid():
            flash('Invalid or expired OTP. Please request a new one.', 'error')
            return render_template('user/transfer_otp.html', **transfer_data)
        
        # Increment attempts
        otp.attempts += 1
        
        if otp.otp_code != otp_code:
            db.session.commit()  # Save attempt count
            if otp.attempts >= 3:
                otp.is_used = True  # Block further attempts
                flash('Too many incorrect attempts. Please start a new transfer.', 'error')
                session.pop('pending_transfer', None)
                return redirect(url_for('user.transfer'))
            
            flash(f'Incorrect OTP. {3 - otp.attempts} attempts remaining.', 'error')
            return render_template('user/transfer_otp.html', **transfer_data)
        
        # Mark OTP as used
        otp.is_used = True
        
        # Get transaction and complete it
        transaction = Transaction.query.get(transfer_data['transaction_id'])
        if not transaction:
            flash('Transaction not found. Please contact support.', 'error')
            return redirect(url_for('user.dashboard'))
        
        # Get users
        sender = User.query.get(transaction.from_user_id)
        recipient = User.query.get(transaction.to_user_id)
        total_amount = transaction.amount + transaction.fees
        
        # Final balance check
        if sender.balance < total_amount:
            transaction.status = 'failed'
            transaction.description += ' (Insufficient funds at completion)'
            db.session.commit()
            flash('Transfer failed: Insufficient balance. Please try again.', 'error')
            session.pop('pending_transfer', None)
            return redirect(url_for('user.dashboard'))
        
        # Complete the transfer
        sender.balance -= total_amount
        recipient.balance += transaction.amount  # Recipient gets amount without fees
        transaction.status = 'completed'
        transaction.completed_at = datetime.utcnow()
        
        db.session.commit()
        
        # Log transaction
        log_transaction(sender.id, 'transfer', transaction.amount, 'completed',
                       f'To: {recipient.username}, Fee: ₦{transaction.fees:.2f}')
        
        # Send notifications
        if sender.phone_number:
            sms_service.send_transaction_alert(
                sender.phone_number, 'Transfer Sent', total_amount, sender.balance
            )
        
        if recipient.phone_number:
            sms_service.send_transaction_alert(
                recipient.phone_number, 'Transfer Received', transaction.amount, recipient.balance
            )
        
        # Generate and send receipt
        receipt_data = {
            'transaction_id': transaction.reference,
            'type': 'transfer',
            'amount': transaction.amount,
            'fees': transaction.fees,
            'status': 'completed',
            'sender': sender.username,
            'recipient': recipient.username,
            'recipient_account': recipient.account_number,
            'description': transaction.description,
            'date': transaction.completed_at.strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Generate PDF receipt
        pdf_receipt = pdf_service.generate_transaction_receipt(receipt_data)
        if pdf_receipt:
            email_service.send_transaction_receipt(sender.email, receipt_data, pdf_receipt)
        
        # Clear pending transfer
        session.pop('pending_transfer', None)
        
        flash(f'Transfer completed successfully! {format_currency(transaction.amount)} sent to {recipient.username}', 'success')
        return redirect(url_for('user.dashboard'))
    
    # GET request - show OTP verification form
    transfer_data = session['pending_transfer']
    return render_template('user/transfer_otp.html', **transfer_data)

@user_bp.route('/resend_otp', methods=['POST'])
@require_login
@rate_limit(max_requests=3, window=300)  # 3 resends per 5 minutes
def resend_otp():
    if 'pending_transfer' not in session:
        return jsonify({'success': False, 'message': 'No pending transfer found'})
    
    user = User.query.get(session['user_id'])
    transfer_data = session['pending_transfer']
    
    # Delete old OTP
    old_otp = OTP.query.get(transfer_data['otp_id'])
    if old_otp:
        db.session.delete(old_otp)
    
    # Generate new OTP
    otp_code = generate_otp()
    otp = OTP()
    otp.user_id = user.id
    otp.otp_code = otp_code
    otp.purpose = 'transfer'
    otp.recipient_account = transfer_data['account_number']
    otp.amount = transfer_data['amount']
    otp.expires_at = datetime.utcnow() + timedelta(minutes=10)
    
    db.session.add(otp)
    db.session.commit()
    
    # Update session
    session['pending_transfer']['otp_id'] = otp.id
    
    # Send new OTP
    if user.phone_number:
        sms_sent = sms_service.send_otp(user.phone_number, otp_code, 'transfer verification')
        if sms_sent:
            return jsonify({'success': True, 'message': 'OTP resent successfully'})
    
    return jsonify({'success': False, 'message': 'Failed to resend OTP'})

@user_bp.route('/add_funds', methods=['GET', 'POST'])
@require_login
@require_csrf
def add_funds():
    user = User.query.get(session['user_id'])
    
    if request.method == 'POST':
        amount = safe_float_conversion(request.form.get('amount'))
        
        if amount <= 0:
            flash('Please enter a valid amount', 'error')
            return render_template('user/add_funds.html', user=user)
        
        if amount < 100:
            flash('Minimum funding amount is ₦100', 'error')
            return render_template('user/add_funds.html', user=user)
        
        if amount > 1000000:
            flash('Maximum funding amount is ₦1,000,000', 'error')
            return render_template('user/add_funds.html', user=user)
        
        # Create payment page using Paystack
        payment_url = bank_service.create_payment_page(
            user.email, 
            amount, 
            url_for('user.verify_payment', _external=True)
        )
        
        if payment_url:
            # Create pending transaction
            transaction = Transaction()
            transaction.to_user_id = user.id
            transaction.amount = amount
            transaction.transaction_type = 'deposit'
            transaction.status = 'pending'
            transaction.description = 'Account funding via bank transfer'
            transaction.reference = generate_transaction_reference()
            
            db.session.add(transaction)
            db.session.commit()
            
            # Store transaction reference for verification
            session['pending_deposit'] = {
                'transaction_id': transaction.id,
                'amount': amount
            }
            
            log_transaction(user.id, 'deposit', amount, 'initiated', 'Paystack payment initiated')
            
            return redirect(payment_url)
        else:
            flash('Unable to process payment at this time. Please try again later.', 'error')
    
    return render_template('user/add_funds.html', user=user)

@user_bp.route('/verify_payment')
@require_login
def verify_payment():
    reference = request.args.get('reference')
    
    if not reference:
        flash('Invalid payment reference', 'error')
        return redirect(url_for('user.dashboard'))
    
    # Verify payment with Paystack
    payment_data = bank_service.verify_payment(reference)
    
    if not payment_data:
        flash('Unable to verify payment. Please contact support if you were charged.', 'error')
        return redirect(url_for('user.dashboard'))
    
    if payment_data['status'] != 'success':
        flash('Payment was not successful. Please try again.', 'error')
        return redirect(url_for('user.add_funds'))
    
    user = User.query.get(session['user_id'])
    amount = payment_data['amount']
    
    # Update user balance
    user.balance += amount
    
    # Create or update transaction
    if 'pending_deposit' in session:
        transaction = Transaction.query.get(session['pending_deposit']['transaction_id'])
        if transaction:
            transaction.status = 'completed'
            transaction.completed_at = datetime.utcnow()
            transaction.reference = reference
        session.pop('pending_deposit', None)
    else:
        # Create new transaction record
        transaction = Transaction()
        transaction.to_user_id = user.id
        transaction.amount = amount
        transaction.transaction_type = 'deposit'
        transaction.status = 'completed'
        transaction.description = 'Account funding via bank transfer'
        transaction.reference = reference
        transaction.completed_at = datetime.utcnow()
        db.session.add(transaction)
    
    db.session.commit()
    
    # Log transaction
    log_transaction(user.id, 'deposit', amount, 'completed', f'Paystack reference: {reference}')
    
    # Send notifications
    if user.phone_number:
        sms_service.send_transaction_alert(user.phone_number, 'Deposit', amount, user.balance)
    
    # Generate receipt
    receipt_data = {
        'transaction_id': reference,
        'type': 'deposit',
        'amount': amount,
        'status': 'completed',
        'description': 'Account funding',
        'date': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    }
    
    pdf_receipt = pdf_service.generate_transaction_receipt(receipt_data)
    if pdf_receipt:
        email_service.send_transaction_receipt(user.email, receipt_data, pdf_receipt)
    
    flash(f'Account funded successfully! {format_currency(amount)} has been added to your balance.', 'success')
    return redirect(url_for('user.dashboard'))

@user_bp.route('/withdraw', methods=['GET', 'POST'])
@require_login
@require_csrf
@rate_limit(max_requests=10, window=3600, per='user')  # 10 withdrawals per hour
def withdraw():
    user = User.query.get(session['user_id'])
    banks = get_nigerian_banks()
    
    if request.method == 'POST':
        amount = safe_float_conversion(request.form.get('amount'))
        bank_code = request.form.get('bank_code', '').strip()
        account_number = request.form.get('account_number', '').strip()
        account_name = request.form.get('account_name', '').strip()
        
        # Validation
        if amount <= 0:
            flash('Please enter a valid amount', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        if amount < 500:
            flash('Minimum withdrawal amount is ₦500', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        if not all([bank_code, account_number, account_name]):
            flash('Please fill in all bank details', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        # Calculate fees
        withdrawal_fee = calculate_transaction_fee(amount, 'withdrawal')
        total_deduction = amount + withdrawal_fee
        
        if total_deduction > user.balance:
            flash(f'Insufficient balance. Amount + Fee: {format_currency(total_deduction)}', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        # Verify bank account
        verified_account = bank_service.verify_account_number(account_number, bank_code)
        if not verified_account:
            flash('Unable to verify bank account details. Please check and try again.', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        # Create transfer recipient
        recipient_code = bank_service.create_transfer_recipient(
            verified_account['account_name'], account_number, bank_code
        )
        
        if not recipient_code:
            flash('Unable to process withdrawal at this time. Please try again later.', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        # Fraud detection
        risk_assessment = fraud_service.assess_transaction_risk(user, amount, 'withdrawal')
        
        if risk_assessment['blocked']:
            flash('Withdrawal blocked due to security concerns. Please contact support.', 'error')
            return render_template('user/withdraw.html', user=user, banks=banks)
        
        # Initiate transfer
        transfer_result = bank_service.initiate_transfer(
            amount, recipient_code, f"Withdrawal to {account_name}"
        )
        
        if transfer_result:
            # Deduct from user balance
            user.balance -= total_deduction
            
            # Create transaction record
            transaction = Transaction()
            transaction.from_user_id = user.id
            transaction.amount = amount
            transaction.fees = withdrawal_fee
            transaction.transaction_type = 'withdrawal'
            transaction.status = 'completed'
            transaction.description = f'Withdrawal to {verified_account["account_name"]} - {account_number}'
            transaction.reference = transfer_result['reference']
            transaction.completed_at = datetime.utcnow()
            
            db.session.add(transaction)
            db.session.commit()
            
            # Log transaction
            log_transaction(user.id, 'withdrawal', amount, 'completed', f'To: {account_name}, Fee: ₦{withdrawal_fee:.2f}')
            
            # Send notifications
            if user.phone_number:
                sms_service.send_transaction_alert(user.phone_number, 'Withdrawal', total_deduction, user.balance)
            
            # Generate receipt
            receipt_data = {
                'transaction_id': transfer_result['reference'],
                'type': 'withdrawal',
                'amount': amount,
                'fees': withdrawal_fee,
                'status': 'completed',
                'recipient': account_name,
                'recipient_account': account_number,
                'description': f'Bank withdrawal to {account_name}',
                'date': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }
            
            pdf_receipt = pdf_service.generate_transaction_receipt(receipt_data)
            if pdf_receipt:
                email_service.send_transaction_receipt(user.email, receipt_data, pdf_receipt)
            
            flash(f'Withdrawal successful! {format_currency(amount)} has been sent to your bank account.', 'success')
            return redirect(url_for('user.dashboard'))
        else:
            flash('Withdrawal failed. Please try again or contact support.', 'error')
    
    return render_template('user/withdraw.html', user=user, banks=banks)

@user_bp.route('/transactions')
@require_login
def transactions():
    user = User.query.get(session['user_id'])
    page = request.args.get('page', 1, type=int)
    transaction_type = request.args.get('type', '')
    
    query = Transaction.query.filter(
        (Transaction.from_user_id == user.id) | (Transaction.to_user_id == user.id)
    )
    
    if transaction_type:
        query = query.filter(Transaction.transaction_type == transaction_type)
    
    transactions = query.order_by(Transaction.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('user/transactions.html',
                         transactions=transactions,
                         transaction_type=transaction_type,
                         user=user)

@user_bp.route('/verify_account', methods=['POST'])
@require_login
@rate_limit(max_requests=50, window=3600, per='user')
def verify_account():
    data = request.get_json() or {}
    account_number = data.get('account_number', '').strip()
    
    if not account_number or not validate_account_number(account_number):
        return jsonify({'success': False, 'message': 'Invalid account number'})
    
    user = User.query.filter_by(account_number=account_number).first()
    if user:
        return jsonify({
            'success': True, 
            'account_holder': user.username,
            'account_number': account_number
        })
    else:
        return jsonify({'success': False, 'message': 'Account not found'})

@user_bp.route('/download_receipt/<int:transaction_id>')
@require_login
def download_receipt(transaction_id):
    user = User.query.get(session['user_id'])
    
    # Find transaction belonging to this user
    transaction = Transaction.query.filter(
        Transaction.id == transaction_id,
        ((Transaction.from_user_id == user.id) | (Transaction.to_user_id == user.id))
    ).first()
    
    if not transaction:
        flash('Transaction not found', 'error')
        return redirect(url_for('user.transactions'))
    
    # Generate receipt data
    receipt_data = {
        'transaction_id': transaction.reference or str(transaction.id),
        'type': transaction.transaction_type,
        'amount': transaction.amount,
        'fees': transaction.fees,
        'status': transaction.status,
        'sender': transaction.sender.username if transaction.sender else None,
        'recipient': transaction.receiver.username if transaction.receiver else None,
        'description': transaction.description,
        'date': transaction.created_at.strftime('%Y-%m-%d %H:%M:%S')
    }
    
    # Generate PDF
    pdf_receipt = pdf_service.generate_transaction_receipt(receipt_data)
    
    if pdf_receipt:
        response = make_response(pdf_receipt)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename=receipt_{transaction.id}.pdf'
        return response
    else:
        flash('Unable to generate receipt', 'error')
        return redirect(url_for('user.transactions'))

@user_bp.route('/account_statement')
@require_login
def account_statement():
    user = User.query.get(session['user_id'])
    start_date = request.args.get('start_date', (datetime.utcnow() - timedelta(days=30)).strftime('%Y-%m-%d'))
    end_date = request.args.get('end_date', datetime.utcnow().strftime('%Y-%m-%d'))
    
    # Get transactions for the period
    transactions = Transaction.query.filter(
        (Transaction.from_user_id == user.id) | (Transaction.to_user_id == user.id),
        Transaction.created_at >= datetime.strptime(start_date, '%Y-%m-%d'),
        Transaction.created_at <= datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
    ).order_by(Transaction.created_at.desc()).all()
    
    # Convert to dict format for PDF service
    transaction_list = [txn.to_dict() for txn in transactions]
    
    user_data = {
        'username': user.username,
        'account_number': user.account_number,
        'balance': user.balance
    }
    
    # Generate PDF statement
    pdf_statement = pdf_service.generate_account_statement(user_data, transaction_list, start_date, end_date)
    
    if pdf_statement:
        response = make_response(pdf_statement)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename=statement_{user.account_number}.pdf'
        return response
    else:
        flash('Unable to generate statement', 'error')
        return redirect(url_for('user.transactions'))
