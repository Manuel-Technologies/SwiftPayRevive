from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from app import db, bcrypt
from models import Admin, User, Transaction, Referral, AuditLog
from utils import format_currency, log_user_activity, paginate_query
from security_middleware import rate_limit, require_csrf
from logging_config import log_security_event
from datetime import datetime, timedelta
import logging

admin_bp = Blueprint('admin', __name__)
logger = logging.getLogger(__name__)

def require_admin(f):
    """Decorator to require admin login"""
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Admin access required', 'error')
            return redirect(url_for('admin.login'))
        
        # Verify admin still exists
        admin = Admin.query.get(session['admin_id'])
        if not admin:
            session.clear()
            flash('Admin session expired', 'error')
            return redirect(url_for('admin.login'))
        
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

@admin_bp.route('/login', methods=['GET', 'POST'])
@rate_limit(max_requests=5, window=300)  # 5 attempts per 5 minutes
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Please provide both username and password', 'error')
            return render_template('admin/login.html')
        
        admin = Admin.query.filter_by(username=username).first()
        
        if admin and bcrypt.check_password_hash(admin.password_hash, password):
            session['admin_id'] = admin.id
            admin.last_login = datetime.utcnow()
            db.session.commit()
            
            log_security_event('admin_login', admin.id, details=f'Admin: {username}')
            flash('Admin login successful!', 'success')
            return redirect(url_for('admin.dashboard'))
        else:
            log_security_event('admin_login_failed', details=f'Failed attempt: {username}')
            flash('Invalid credentials', 'error')
    
    return render_template('admin/login.html')

@admin_bp.route('/logout')
def logout():
    admin_id = session.get('admin_id')
    if admin_id:
        log_security_event('admin_logout', admin_id)
    
    session.clear()
    flash('Admin logged out successfully', 'info')
    return redirect(url_for('admin.login'))

@admin_bp.route('/dashboard')
@require_admin
def dashboard():
    # Get key metrics
    total_users = User.query.count()
    active_users = User.query.filter(User.last_login >= datetime.utcnow() - timedelta(days=30)).count()
    suspended_users = User.query.filter_by(is_suspended=True).count()
    
    total_transactions = Transaction.query.count()
    completed_transactions = Transaction.query.filter_by(status='completed').count()
    pending_transactions = Transaction.query.filter_by(status='pending').count()
    failed_transactions = Transaction.query.filter_by(status='failed').count()
    
    # Transaction volume
    total_volume = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.status == 'completed'
    ).scalar() or 0
    
    # Today's metrics
    today = datetime.utcnow().date()
    today_transactions = Transaction.query.filter(
        db.func.date(Transaction.created_at) == today
    ).count()
    
    today_volume = db.session.query(db.func.sum(Transaction.amount)).filter(
        db.func.date(Transaction.created_at) == today,
        Transaction.status == 'completed'
    ).scalar() or 0
    
    today_signups = User.query.filter(
        db.func.date(User.created_at) == today
    ).count()
    
    # Recent activity
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    recent_transactions = Transaction.query.order_by(Transaction.created_at.desc()).limit(10).all()
    
    # High-risk transactions (flagged or requiring review)
    high_risk_transactions = Transaction.query.filter(
        (Transaction.is_flagged == True) | (Transaction.requires_review == True),
        Transaction.status == 'pending'
    ).order_by(Transaction.created_at.desc()).limit(10).all()
    
    # System alerts
    alerts = []
    
    # Check for unusual activity
    if pending_transactions > 50:
        alerts.append({
            'type': 'warning',
            'message': f'{pending_transactions} transactions pending review'
        })
    
    if suspended_users > 10:
        alerts.append({
            'type': 'danger',
            'message': f'{suspended_users} users currently suspended'
        })
    
    return render_template('admin/dashboard.html',
                         total_users=total_users,
                         active_users=active_users,
                         suspended_users=suspended_users,
                         total_transactions=total_transactions,
                         completed_transactions=completed_transactions,
                         pending_transactions=pending_transactions,
                         failed_transactions=failed_transactions,
                         total_volume=total_volume,
                         today_transactions=today_transactions,
                         today_volume=today_volume,
                         today_signups=today_signups,
                         recent_users=recent_users,
                         recent_transactions=recent_transactions,
                         high_risk_transactions=high_risk_transactions,
                         alerts=alerts,
                         format_currency=format_currency)

@admin_bp.route('/users')
@require_admin
def users():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '').strip()
    status_filter = request.args.get('status', '')
    
    query = User.query
    
    if search:
        query = query.filter(
            (User.username.contains(search)) |
            (User.email.contains(search)) |
            (User.account_number.contains(search))
        )
    
    if status_filter == 'suspended':
        query = query.filter_by(is_suspended=True)
    elif status_filter == 'active':
        query = query.filter_by(is_suspended=False)
    
    users = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/users.html', 
                         users=users, 
                         search=search,
                         status_filter=status_filter,
                         format_currency=format_currency)

@admin_bp.route('/users/<int:user_id>/toggle_suspension', methods=['POST'])
@require_admin
@require_csrf
def toggle_user_suspension(user_id):
    user = User.query.get_or_404(user_id)
    admin = Admin.query.get(session['admin_id'])
    
    user.is_suspended = not user.is_suspended
    db.session.commit()
    
    action = "suspended" if user.is_suspended else "reactivated"
    
    # Log admin action
    audit_log = AuditLog()
    audit_log.admin_id = admin.id
    audit_log.action = f'user_{action}'
    audit_log.details = f'User {user.username} (ID: {user.id}) {action} by admin {admin.username}'
    audit_log.ip_address = request.remote_addr
    audit_log.user_agent = request.headers.get('User-Agent')
    
    db.session.add(audit_log)
    db.session.commit()
    
    log_security_event(f'user_{action}', user_id=user.id, details=f'By admin: {admin.username}')
    flash(f'User {user.username} has been {action}', 'success')
    
    return redirect(url_for('admin.users'))

@admin_bp.route('/users/<int:user_id>/add_balance', methods=['POST'])
@require_admin
@require_csrf
def add_user_balance(user_id):
    user = User.query.get_or_404(user_id)
    admin = Admin.query.get(session['admin_id'])
    
    try:
        amount = float(request.form.get('amount', 0))
        reason = request.form.get('reason', '').strip()
    except (ValueError, TypeError):
        flash('Invalid amount entered', 'error')
        return redirect(url_for('admin.users'))
    
    if amount <= 0:
        flash('Amount must be greater than 0', 'error')
        return redirect(url_for('admin.users'))
    
    if amount > 1000000:
        flash('Maximum adjustment amount is ₦1,000,000', 'error')
        return redirect(url_for('admin.users'))
    
    # Update balance
    old_balance = user.balance
    user.balance += amount
    
    # Create transaction record
    transaction = Transaction()
    transaction.to_user_id = user.id
    transaction.amount = amount
    transaction.transaction_type = 'deposit'
    transaction.status = 'completed'
    transaction.description = f'Admin balance adjustment: {reason}' if reason else 'Admin balance adjustment'
    transaction.completed_at = datetime.utcnow()
    
    db.session.add(transaction)
    
    # Log admin action
    audit_log = AuditLog()
    audit_log.admin_id = admin.id
    audit_log.user_id = user.id
    audit_log.action = 'balance_adjustment'
    audit_log.details = f'Added ₦{amount:,.2f} to {user.username}. Balance: ₦{old_balance:,.2f} → ₦{user.balance:,.2f}. Reason: {reason}'
    audit_log.ip_address = request.remote_addr
    
    db.session.add(audit_log)
    db.session.commit()
    
    flash(f'Added {format_currency(amount)} to {user.username} balance', 'success')
    return redirect(url_for('admin.users'))

@admin_bp.route('/users/<int:user_id>/deduct_balance', methods=['POST'])
@require_admin
@require_csrf
def deduct_user_balance(user_id):
    user = User.query.get_or_404(user_id)
    admin = Admin.query.get(session['admin_id'])
    
    try:
        amount = float(request.form.get('amount', 0))
        reason = request.form.get('reason', '').strip()
    except (ValueError, TypeError):
        flash('Invalid amount entered', 'error')
        return redirect(url_for('admin.users'))
    
    if amount <= 0:
        flash('Amount must be greater than 0', 'error')
        return redirect(url_for('admin.users'))
    
    if amount > user.balance:
        flash('Cannot deduct more than available balance', 'error')
        return redirect(url_for('admin.users'))
    
    # Update balance
    old_balance = user.balance
    user.balance -= amount
    
    # Create transaction record
    transaction = Transaction()
    transaction.from_user_id = user.id
    transaction.amount = amount
    transaction.transaction_type = 'withdrawal'
    transaction.status = 'completed'
    transaction.description = f'Admin balance deduction: {reason}' if reason else 'Admin balance deduction'
    transaction.completed_at = datetime.utcnow()
    
    db.session.add(transaction)
    
    # Log admin action
    audit_log = AuditLog()
    audit_log.admin_id = admin.id
    audit_log.user_id = user.id
    audit_log.action = 'balance_deduction'
    audit_log.details = f'Deducted ₦{amount:,.2f} from {user.username}. Balance: ₦{old_balance:,.2f} → ₦{user.balance:,.2f}. Reason: {reason}'
    audit_log.ip_address = request.remote_addr
    
    db.session.add(audit_log)
    db.session.commit()
    
    flash(f'Deducted {format_currency(amount)} from {user.username} balance', 'success')
    return redirect(url_for('admin.users'))

@admin_bp.route('/transactions')
@require_admin
def transactions():
    page = request.args.get('page', 1, type=int)
    transaction_type = request.args.get('type', '')
    status = request.args.get('status', '')
    search = request.args.get('search', '').strip()
    
    query = Transaction.query
    
    if transaction_type:
        query = query.filter(Transaction.transaction_type == transaction_type)
    
    if status:
        query = query.filter(Transaction.status == status)
    
    if search:
        # Search by reference or user details
        query = query.join(User, (Transaction.from_user_id == User.id) | (Transaction.to_user_id == User.id)).filter(
            (Transaction.reference.contains(search)) |
            (User.username.contains(search)) |
            (User.account_number.contains(search))
        )
    
    transactions = query.order_by(Transaction.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template('admin/transactions.html',
                         transactions=transactions,
                         transaction_type=transaction_type,
                         status=status,
                         search=search,
                         format_currency=format_currency)

@admin_bp.route('/transactions/<int:transaction_id>/approve', methods=['POST'])
@require_admin
@require_csrf
def approve_transaction(transaction_id):
    transaction = Transaction.query.get_or_404(transaction_id)
    admin = Admin.query.get(session['admin_id'])
    
    if transaction.status != 'pending':
        flash('Transaction is not pending approval', 'error')
        return redirect(url_for('admin.transactions'))
    
    if transaction.transaction_type == 'transfer':
        sender = User.query.get(transaction.from_user_id)
        recipient = User.query.get(transaction.to_user_id)
        total_amount = transaction.amount + (transaction.fees or 0)
        
        if sender.balance >= total_amount:
            # Execute the transfer
            sender.balance -= total_amount
            recipient.balance += transaction.amount
            transaction.status = 'completed'
            transaction.completed_at = datetime.utcnow()
            
            # Send notifications
            from sms_service import sms_service
            if sender.phone_number:
                sms_service.send_transaction_alert(sender.phone_number, 'Transfer Approved', total_amount, sender.balance)
            if recipient.phone_number:
                sms_service.send_transaction_alert(recipient.phone_number, 'Transfer Received', transaction.amount, recipient.balance)
        else:
            transaction.status = 'failed'
            transaction.description += ' (Insufficient funds at approval)'
    
    elif transaction.transaction_type in ['deposit', 'withdrawal']:
        transaction.status = 'completed'
        transaction.completed_at = datetime.utcnow()
    
    # Log admin action
    audit_log = AuditLog()
    audit_log.admin_id = admin.id
    audit_log.action = 'transaction_approved'
    audit_log.details = f'Transaction {transaction.id} approved - {transaction.transaction_type} of ₦{transaction.amount:,.2f}'
    audit_log.ip_address = request.remote_addr
    
    db.session.add(audit_log)
    db.session.commit()
    
    flash(f'Transaction {transaction_id} has been approved', 'success')
    return redirect(url_for('admin.transactions'))

@admin_bp.route('/transactions/<int:transaction_id>/reject', methods=['POST'])
@require_admin
@require_csrf
def reject_transaction(transaction_id):
    transaction = Transaction.query.get_or_404(transaction_id)
    admin = Admin.query.get(session['admin_id'])
    
    if transaction.status != 'pending':
        flash('Transaction is not pending', 'error')
        return redirect(url_for('admin.transactions'))
    
    reason = request.form.get('reason', '').strip()
    transaction.status = 'failed'
    transaction.description += f' (Rejected by admin: {reason})'
    
    # Log admin action
    audit_log = AuditLog()
    audit_log.admin_id = admin.id
    audit_log.action = 'transaction_rejected'
    audit_log.details = f'Transaction {transaction.id} rejected - Reason: {reason}'
    audit_log.ip_address = request.remote_addr
    
    db.session.add(audit_log)
    db.session.commit()
    
    flash(f'Transaction {transaction_id} has been rejected', 'success')
    return redirect(url_for('admin.transactions'))

@admin_bp.route('/analytics')
@require_admin
def analytics():
    # Date range for analytics
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    
    # Transaction volume trends (last 30 days)
    daily_volumes = db.session.query(
        db.func.date(Transaction.created_at).label('date'),
        db.func.sum(Transaction.amount).label('volume'),
        db.func.count(Transaction.id).label('count')
    ).filter(
        Transaction.created_at >= thirty_days_ago,
        Transaction.status == 'completed'
    ).group_by(db.func.date(Transaction.created_at)).order_by('date').all()
    
    # User growth (last 30 days)
    daily_signups = db.session.query(
        db.func.date(User.created_at).label('date'),
        db.func.count(User.id).label('signups')
    ).filter(
        User.created_at >= thirty_days_ago
    ).group_by(db.func.date(User.created_at)).order_by('date').all()
    
    # Top users by balance
    top_users_by_balance = User.query.order_by(User.balance.desc()).limit(10).all()
    
    # Top users by transaction volume
    top_users_by_volume = db.session.query(
        User,
        db.func.sum(Transaction.amount).label('total_volume')
    ).join(Transaction, (Transaction.from_user_id == User.id) | (Transaction.to_user_id == User.id)).filter(
        Transaction.status == 'completed'
    ).group_by(User.id).order_by(db.text('total_volume DESC')).limit(10).all()
    
    # Transaction types breakdown
    transaction_types = db.session.query(
        Transaction.transaction_type,
        db.func.count(Transaction.id).label('count'),
        db.func.sum(Transaction.amount).label('volume')
    ).filter(
        Transaction.status == 'completed'
    ).group_by(Transaction.transaction_type).all()
    
    # Risk analysis
    high_risk_users = db.session.query(
        User,
        db.func.count(Transaction.id).label('flagged_count')
    ).join(Transaction).filter(
        Transaction.is_flagged == True
    ).group_by(User.id).order_by(db.text('flagged_count DESC')).limit(10).all()
    
    # Revenue analytics (fees collected)
    total_fees = db.session.query(db.func.sum(Transaction.fees)).filter(
        Transaction.status == 'completed',
        Transaction.fees.isnot(None)
    ).scalar() or 0
    
    weekly_fees = db.session.query(db.func.sum(Transaction.fees)).filter(
        Transaction.status == 'completed',
        Transaction.fees.isnot(None),
        Transaction.created_at >= seven_days_ago
    ).scalar() or 0
    
    return render_template('admin/analytics.html',
                         daily_volumes=daily_volumes,
                         daily_signups=daily_signups,
                         top_users_by_balance=top_users_by_balance,
                         top_users_by_volume=top_users_by_volume,
                         transaction_types=transaction_types,
                         high_risk_users=high_risk_users,
                         total_fees=total_fees,
                         weekly_fees=weekly_fees,
                         format_currency=format_currency)

@admin_bp.route('/audit_logs')
@require_admin
def audit_logs():
    page = request.args.get('page', 1, type=int)
    action_filter = request.args.get('action', '')
    
    query = AuditLog.query
    
    if action_filter:
        query = query.filter(AuditLog.action.contains(action_filter))
    
    logs = query.order_by(AuditLog.created_at.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    
    return render_template('admin/audit_logs.html', logs=logs, action_filter=action_filter)

@admin_bp.route('/system_health')
@require_admin
def system_health():
    # System health metrics
    health_data = {
        'database_status': 'healthy',
        'total_users': User.query.count(),
        'active_sessions': len([s for s in session.keys()]),
        'pending_transactions': Transaction.query.filter_by(status='pending').count(),
        'failed_transactions_24h': Transaction.query.filter(
            Transaction.status == 'failed',
            Transaction.created_at >= datetime.utcnow() - timedelta(hours=24)
        ).count(),
        'error_rate': 0.0  # Would be calculated from logs in production
    }
    
    return render_template('admin/system_health.html', health_data=health_data)
