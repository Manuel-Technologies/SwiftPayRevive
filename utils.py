import random
import string
import re
from datetime import datetime
from typing import Optional, Dict, List

def generate_account_number():
    """Generate a unique 10-digit account number"""
    return ''.join([str(random.randint(0, 9)) for _ in range(10)])

def generate_referral_code():
    """Generate a unique 8-character referral code"""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))

def generate_transaction_reference():
    """Generate unique transaction reference"""
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"SP{timestamp}{random_suffix}"

def format_currency(amount):
    """Format amount as Nigerian Naira"""
    return f"₦{amount:,.2f}"

def validate_account_number(account_number):
    """Validate account number format"""
    if not account_number or len(account_number) != 10:
        return False
    return account_number.isdigit()

def validate_phone_number(phone_number: str) -> bool:
    """Validate Nigerian phone number format"""
    if not phone_number:
        return False
    
    # Remove any non-digit characters
    clean_number = re.sub(r'\D', '', phone_number)
    
    # Check Nigerian phone number patterns
    patterns = [
        r'^0[7-9][0-1]\d{8}$',    # 0701234567
        r'^234[7-9][0-1]\d{8}$',  # 2347012345678
        r'^[7-9][0-1]\d{8}$'      # 7012345678
    ]
    
    for pattern in patterns:
        if re.match(pattern, clean_number):
            return True
    
    return False

def validate_email(email: str) -> bool:
    """Validate email format"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))

def is_suspicious_activity(user, amount, transaction_type):
    """Enhanced fraud detection - flag suspicious transactions"""
    from fraud_detection import fraud_service
    
    # Use the advanced fraud detection service
    risk_assessment = fraud_service.assess_transaction_risk(
        user, amount, transaction_type
    )
    
    return risk_assessment['requires_review'] or risk_assessment['blocked']

def calculate_transaction_fee(amount: float, transaction_type: str) -> float:
    """Calculate transaction fees"""
    fee_rates = {
        'transfer': 0.005,  # 0.5% for transfers
        'withdrawal': 0.01,  # 1% for withdrawals
        'deposit': 0.0,     # No fee for deposits
    }
    
    base_fee = amount * fee_rates.get(transaction_type, 0)
    
    # Minimum and maximum fee limits
    if transaction_type == 'transfer':
        return max(min(base_fee, 100), 5)  # Min ₦5, Max ₦100
    elif transaction_type == 'withdrawal':
        return max(min(base_fee, 500), 50)  # Min ₦50, Max ₦500
    
    return base_fee

def mask_account_number(account_number: str) -> str:
    """Mask account number for display (show first 4 and last 2 digits)"""
    if not account_number or len(account_number) < 6:
        return account_number
    
    return f"{account_number[:4]}****{account_number[-2:]}"

def mask_phone_number(phone_number: str) -> str:
    """Mask phone number for display"""
    if not phone_number or len(phone_number) < 8:
        return phone_number
    
    return f"***-***-{phone_number[-4:]}"

def generate_otp(length: int = 6) -> str:
    """Generate numeric OTP"""
    return ''.join(random.choices(string.digits, k=length))

def format_transaction_description(transaction_type: str, sender_name: str = None, recipient_name: str = None, description: str = None) -> str:
    """Format transaction description based on type"""
    if transaction_type == 'transfer' and recipient_name:
        base = f"Transfer to {recipient_name}"
    elif transaction_type == 'deposit':
        base = "Account funding"
    elif transaction_type == 'withdrawal':
        base = "Bank withdrawal"
    elif transaction_type == 'referral_bonus':
        base = "Referral bonus"
    else:
        base = transaction_type.title()
    
    if description:
        return f"{base}: {description}"
    return base

def get_transaction_color(transaction_type: str, status: str) -> str:
    """Get CSS color class for transaction display"""
    if status == 'failed':
        return 'text-danger'
    elif status == 'pending':
        return 'text-warning'
    elif transaction_type in ['deposit', 'referral_bonus']:
        return 'text-success'
    elif transaction_type in ['transfer', 'withdrawal']:
        return 'text-primary'
    else:
        return 'text-muted'

def paginate_query(query, page: int, per_page: int = 20):
    """Helper function for pagination"""
    return query.paginate(
        page=page,
        per_page=per_page,
        error_out=False
    )

def safe_float_conversion(value, default: float = 0.0) -> float:
    """Safely convert value to float"""
    try:
        return float(value) if value else default
    except (ValueError, TypeError):
        return default

def get_nigerian_banks() -> List[Dict]:
    """Get list of major Nigerian banks"""
    return [
        {"name": "Access Bank", "code": "044"},
        {"name": "Citibank Nigeria", "code": "023"},
        {"name": "Diamond Bank", "code": "063"},
        {"name": "Ecobank Nigeria", "code": "050"},
        {"name": "Fidelity Bank", "code": "070"},
        {"name": "First Bank of Nigeria", "code": "011"},
        {"name": "First City Monument Bank", "code": "214"},
        {"name": "Guaranty Trust Bank", "code": "058"},
        {"name": "Heritage Bank", "code": "030"},
        {"name": "Keystone Bank", "code": "082"},
        {"name": "Polaris Bank", "code": "076"},
        {"name": "Providus Bank", "code": "101"},
        {"name": "Stanbic IBTC Bank", "code": "221"},
        {"name": "Standard Chartered Bank", "code": "068"},
        {"name": "Sterling Bank", "code": "232"},
        {"name": "Union Bank of Nigeria", "code": "032"},
        {"name": "United Bank For Africa", "code": "033"},
        {"name": "Unity Bank", "code": "215"},
        {"name": "Wema Bank", "code": "035"},
        {"name": "Zenith Bank", "code": "057"}
    ]

def log_user_activity(user_id: int, action: str, details: str = "", ip_address: str = None):
    """Log user activity for audit trail"""
    from models import AuditLog
    from app import db
    
    try:
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            details=details,
            ip_address=ip_address
        )
        db.session.add(audit_log)
        db.session.commit()
    except Exception as e:
        # Don't let audit logging break the main flow
        pass

def calculate_referral_earnings(user_id: int) -> float:
    """Calculate total referral earnings for a user"""
    from models import Transaction
    from app import db
    
    total_earnings = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.to_user_id == user_id,
        Transaction.transaction_type == 'referral_bonus',
        Transaction.status == 'completed'
    ).scalar()
    
    return total_earnings or 0.0
