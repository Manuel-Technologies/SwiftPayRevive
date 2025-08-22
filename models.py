from datetime import datetime
from app import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    account_number = db.Column(db.String(10), unique=True, nullable=False)
    phone_number = db.Column(db.String(15), nullable=True)  # For SMS notifications
    balance = db.Column(db.Float, default=0.0)
    referral_code = db.Column(db.String(10), unique=True, nullable=False)
    referred_by = db.Column(db.String(10), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, default=datetime.utcnow)
    is_suspended = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)  # Email/phone verification
    failed_login_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)

    # Relationships
    sent_transactions = db.relationship('Transaction', foreign_keys='Transaction.from_user_id', backref='sender', lazy='dynamic')
    received_transactions = db.relationship('Transaction', foreign_keys='Transaction.to_user_id', backref='receiver', lazy='dynamic')
    referrals = db.relationship('Referral', foreign_keys='Referral.referrer_id', backref='referrer_user', lazy='dynamic')
    otps = db.relationship('OTP', backref='user', lazy='dynamic')

    def __repr__(self):
        return f'<User {self.username}>'
    
    def is_account_locked(self):
        """Check if account is currently locked"""
        if self.locked_until:
            return datetime.utcnow() < self.locked_until
        return False
    
    def get_transaction_history(self, limit=50):
        """Get user's transaction history"""
        return db.session.query(Transaction).filter(
            (Transaction.from_user_id == self.id) | (Transaction.to_user_id == self.id)
        ).order_by(Transaction.created_at.desc()).limit(limit).all()

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    from_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    to_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    amount = db.Column(db.Float, nullable=False)
    transaction_type = db.Column(db.String(20), nullable=False)  # transfer, deposit, withdrawal, referral_bonus
    status = db.Column(db.String(20), default='pending')  # pending, completed, failed, cancelled
    description = db.Column(db.String(200))
    reference = db.Column(db.String(100), unique=True, nullable=True)  # External reference (bank, payment gateway)
    fees = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    
    # Risk assessment fields
    risk_score = db.Column(db.Float, default=0.0)
    risk_level = db.Column(db.String(20), default='low')  # low, medium, high, critical
    requires_review = db.Column(db.Boolean, default=False)
    
    # Fraud detection
    is_flagged = db.Column(db.Boolean, default=False)
    flagged_reason = db.Column(db.String(200), nullable=True)

    def __repr__(self):
        return f'<Transaction {self.id}: {self.transaction_type} - ₦{self.amount}>'
    
    def to_dict(self):
        """Convert transaction to dictionary for JSON serialization"""
        return {
            'id': self.id,
            'amount': self.amount,
            'type': self.transaction_type,
            'status': self.status,
            'description': self.description,
            'date': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'sender': self.sender.username if self.sender else None,
            'recipient': self.receiver.username if self.receiver else None,
            'reference': self.reference
        }

class Referral(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    referrer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    referred_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    bonus_amount = db.Column(db.Float, default=1000.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_paid = db.Column(db.Boolean, default=False)

    def __repr__(self):
        return f'<Referral {self.id}: {self.referrer_id} -> {self.referred_user_id}>'

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, default=datetime.utcnow)
    is_super_admin = db.Column(db.Boolean, default=False)

    def __repr__(self):
        return f'<Admin {self.username}>'

class OTP(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    otp_code = db.Column(db.String(6), nullable=False)
    purpose = db.Column(db.String(50), nullable=False)  # 'transfer', 'withdrawal', 'login', 'signup'
    recipient_account = db.Column(db.String(10), nullable=True)  # For transfer verification
    amount = db.Column(db.Float, nullable=True)  # For transaction verification
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_used = db.Column(db.Boolean, default=False)
    attempts = db.Column(db.Integer, default=0)  # Track verification attempts

    def __repr__(self):
        return f'<OTP {self.id}: {self.otp_code} for user {self.user_id}>'

    def is_expired(self):
        return datetime.utcnow() > self.expires_at
    
    def is_valid(self):
        return not self.is_used and not self.is_expired() and self.attempts < 3

class AuditLog(db.Model):
    """Audit trail for important actions"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('admin.id'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<AuditLog {self.id}: {self.action}>'

class BankAccount(db.Model):
    """User's linked bank accounts"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    bank_name = db.Column(db.String(100), nullable=False)
    bank_code = db.Column(db.String(10), nullable=False)
    account_number = db.Column(db.String(20), nullable=False)
    account_name = db.Column(db.String(100), nullable=False)
    is_verified = db.Column(db.Boolean, default=False)
    is_primary = db.Column(db.Boolean, default=False)
    recipient_code = db.Column(db.String(100), nullable=True)  # Paystack recipient code
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='bank_accounts')

    def __repr__(self):
        return f'<BankAccount {self.account_number} - {self.bank_name}>'
