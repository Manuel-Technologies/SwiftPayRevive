from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app import db, bcrypt
from models import User, Admin, Transaction
from utils import generate_account_number, generate_referral_code, log_user_activity
from sms_service import sms_service
from email_service import email_service
from security_middleware import track_failed_login, is_account_locked, clear_failed_login_attempts, rate_limit
from logging_config import log_security_event
import logging
from datetime import datetime, timedelta

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger('security')

@auth_bp.route('/login', methods=['GET', 'POST'])
@rate_limit(max_requests=10, window=300)  # 10 attempts per 5 minutes
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        
        if not email or not password:
            flash('Please provide both email and password', 'error')
            return render_template('auth/login.html')
        
        # Check if account is locked
        client_ip = request.remote_addr
        if is_account_locked(client_ip, email):
            flash('Account temporarily locked due to multiple failed login attempts. Try again later.', 'error')
            log_security_event('account_locked', details=f'IP: {client_ip}, Email: {email}')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(email=email).first()
        
        if user and bcrypt.check_password_hash(user.password_hash, password):
            if user.is_suspended:
                flash('Your account has been suspended. Please contact support.', 'error')
                log_security_event('suspended_account_login_attempt', user_id=user.id)
                return render_template('auth/login.html')
            
            if user.is_account_locked():
                flash('Your account is temporarily locked. Please contact support.', 'error')
                log_security_event('locked_account_login_attempt', user_id=user.id)
                return render_template('auth/login.html')
            
            # Successful login
            session['user_id'] = user.id
            user.last_login = datetime.utcnow()
            user.failed_login_attempts = 0
            user.locked_until = None
            db.session.commit()
            
            # Clear failed login tracking
            clear_failed_login_attempts(client_ip, email)
            
            # Log successful login
            log_security_event('successful_login', user_id=user.id)
            log_user_activity(user.id, 'login', f'Successful login from {client_ip}', client_ip)
            
            flash('Login successful!', 'success')
            return redirect(url_for('user.dashboard'))
        else:
            # Failed login
            track_failed_login(client_ip, email)
            
            if user:
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= 5:
                    user.locked_until = datetime.utcnow() + timedelta(minutes=30)
                    log_security_event('account_locked_due_to_failed_attempts', user_id=user.id)
                db.session.commit()
            
            log_security_event('failed_login', user_id=user.id if user else None, details=f'Email: {email}')
            flash('Invalid email or password', 'error')
            
    return render_template('auth/login.html')

@auth_bp.route('/signup', methods=['GET', 'POST'])
@rate_limit(max_requests=5, window=300)  # 5 signups per 5 minutes per IP
def signup():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        phone_number = request.form.get('phone_number', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        referral_code = request.form.get('referral_code', '').strip()
        
        # Validation
        if not all([username, email, password, confirm_password]):
            flash('Please fill in all required fields', 'error')
            return render_template('auth/signup.html')
        
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('auth/signup.html')
        
        if len(password) < 8:
            flash('Password must be at least 8 characters long', 'error')
            return render_template('auth/signup.html')
        
        # Check password strength
        if not any(c.isupper() for c in password) or not any(c.isdigit() for c in password):
            flash('Password must contain at least one uppercase letter and one number', 'error')
            return render_template('auth/signup.html')
        
        # Check if user already exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'error')
            return render_template('auth/signup.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already taken', 'error')
            return render_template('auth/signup.html')
        
        # Validate phone number
        from utils import validate_phone_number
        if phone_number and not validate_phone_number(phone_number):
            flash('Please enter a valid Nigerian phone number', 'error')
            return render_template('auth/signup.html')
        
        # Generate unique account number and referral code
        account_number = generate_account_number()
        while User.query.filter_by(account_number=account_number).first():
            account_number = generate_account_number()
        
        user_referral_code = generate_referral_code()
        while User.query.filter_by(referral_code=user_referral_code).first():
            user_referral_code = generate_referral_code()
        
        # Create user
        try:
            user = User()
            user.username = username
            user.email = email
            user.phone_number = phone_number
            user.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
            user.account_number = account_number
            user.referral_code = user_referral_code
            user.referred_by = referral_code if referral_code else None
            
            db.session.add(user)
            db.session.flush()  # To get the user ID
            
            # Process referral bonus
            if referral_code:
                referrer = User.query.filter_by(referral_code=referral_code).first()
                if referrer:
                    # Add referral bonus to referrer
                    bonus_amount = 1000.0
                    referrer.balance += bonus_amount
                    
                    # Create referral record
                    from models import Referral
                    referral = Referral()
                    referral.referrer_id = referrer.id
                    referral.referred_user_id = user.id
                    referral.bonus_amount = bonus_amount
                    referral.is_paid = True
                    db.session.add(referral)
                    
                    # Create transaction record
                    transaction = Transaction()
                    transaction.to_user_id = referrer.id
                    transaction.amount = bonus_amount
                    transaction.transaction_type = 'referral_bonus'
                    transaction.status = 'completed'
                    transaction.description = f'Referral bonus for inviting {username}'
                    db.session.add(transaction)
                    
                    logger.info(f"Referral bonus of ₦{bonus_amount} credited to {referrer.username}")
                    
                    # Send notification to referrer
                    if referrer.phone_number:
                        sms_service.send_transaction_alert(
                            referrer.phone_number,
                            'referral_bonus',
                            bonus_amount,
                            referrer.balance
                        )
            
            db.session.commit()
            
            # Send welcome email
            email_service.send_welcome_email(
                user.email,
                user.username,
                user.account_number
            )
            
            # Log user registration
            log_security_event('user_registration', user_id=user.id, details=f'Username: {username}')
            log_user_activity(user.id, 'signup', 'New account created', request.remote_addr)
            
            flash('Account created successfully! You can now login.', 'success')
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error creating user account: {str(e)}")
            flash('An error occurred while creating your account. Please try again.', 'error')
    
    return render_template('auth/signup.html')

@auth_bp.route('/logout')
def logout():
    user_id = session.get('user_id')
    if user_id:
        log_security_event('user_logout', user_id=user_id)
        log_user_activity(user_id, 'logout', 'User logged out', request.remote_addr)
    
    session.clear()
    flash('You have been logged out successfully', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
@rate_limit(max_requests=3, window=300)  # 3 attempts per 5 minutes
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        if not email:
            flash('Please enter your email address', 'error')
            return render_template('auth/forgot_password.html')
        
        user = User.query.filter_by(email=email).first()
        if user:
            # Generate password reset token (OTP)
            from models import OTP
            from utils import generate_otp
            from datetime import datetime, timedelta
            
            # Delete any existing password reset OTPs
            OTP.query.filter_by(user_id=user.id, purpose='password_reset').delete()
            
            otp_code = generate_otp()
            otp = OTP()
            otp.user_id = user.id
            otp.otp_code = otp_code
            otp.purpose = 'password_reset'
            otp.expires_at = datetime.utcnow() + timedelta(minutes=15)  # 15 minutes expiry
            
            db.session.add(otp)
            db.session.commit()
            
            # Send reset code via SMS and email
            if user.phone_number:
                sms_service.send_otp(user.phone_number, otp_code, 'password reset')
            
            # Send email (always)
            # In a real implementation, you'd send the OTP via email too
            
            log_security_event('password_reset_requested', user_id=user.id)
            
        # Always show success message for security (don't reveal if email exists)
        flash('If an account with that email exists, a reset code has been sent to your phone.', 'info')
        return redirect(url_for('auth.reset_password'))
    
    return render_template('auth/forgot_password.html')

@auth_bp.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        otp_code = request.form.get('otp_code', '').strip()
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not all([email, otp_code, new_password, confirm_password]):
            flash('Please fill in all fields', 'error')
            return render_template('auth/reset_password.html')
        
        if new_password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('auth/reset_password.html')
        
        if len(new_password) < 8:
            flash('Password must be at least 8 characters long', 'error')
            return render_template('auth/reset_password.html')
        
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('Invalid email address', 'error')
            return render_template('auth/reset_password.html')
        
        # Verify OTP
        from models import OTP
        otp = OTP.query.filter_by(
            user_id=user.id,
            otp_code=otp_code,
            purpose='password_reset'
        ).first()
        
        if not otp or not otp.is_valid():
            flash('Invalid or expired reset code', 'error')
            return render_template('auth/reset_password.html')
        
        # Update password
        user.password_hash = bcrypt.generate_password_hash(new_password).decode('utf-8')
        user.failed_login_attempts = 0
        user.locked_until = None
        
        # Mark OTP as used
        otp.is_used = True
        
        db.session.commit()
        
        # Send security alert
        if user.phone_number:
            sms_service.send_security_alert(
                user.phone_number,
                'Password Changed',
                'Your SwiftPay password was successfully changed.'
            )
        
        log_security_event('password_reset_completed', user_id=user.id)
        log_user_activity(user.id, 'password_reset', 'Password reset completed', request.remote_addr)
        
        flash('Password reset successfully! You can now login with your new password.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/reset_password.html')
