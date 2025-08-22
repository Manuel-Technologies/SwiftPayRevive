import logging
import logging.handlers
import os
from datetime import datetime

def setup_logging():
    """Configure comprehensive logging for the application"""
    
    # Create logs directory if it doesn't exist
    log_dir = 'logs'
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # Configure root logger
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),  # Console output
            logging.handlers.RotatingFileHandler(
                os.path.join(log_dir, 'swiftpay.log'),
                maxBytes=10*1024*1024,  # 10MB
                backupCount=5
            )
        ]
    )
    
    # Create specific loggers for different components
    
    # Transaction logger - for all financial transactions
    transaction_logger = logging.getLogger('transactions')
    transaction_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, 'transactions.log'),
        maxBytes=50*1024*1024,  # 50MB for transaction logs
        backupCount=10
    )
    transaction_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    )
    transaction_logger.addHandler(transaction_handler)
    transaction_logger.setLevel(logging.INFO)
    
    # Security logger - for authentication and security events
    security_logger = logging.getLogger('security')
    security_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, 'security.log'),
        maxBytes=20*1024*1024,  # 20MB
        backupCount=10
    )
    security_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    )
    security_logger.addHandler(security_handler)
    security_logger.setLevel(logging.INFO)
    
    # Fraud detection logger
    fraud_logger = logging.getLogger('fraud')
    fraud_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, 'fraud.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    fraud_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    )
    fraud_logger.addHandler(fraud_handler)
    fraud_logger.setLevel(logging.WARNING)
    
    return {
        'app': logging.getLogger(__name__),
        'transactions': transaction_logger,
        'security': security_logger,
        'fraud': fraud_logger
    }

def log_transaction(user_id, transaction_type, amount, status, description=""):
    """Log transaction details"""
    logger = logging.getLogger('transactions')
    logger.info(f"User: {user_id} | Type: {transaction_type} | Amount: ₦{amount:,.2f} | Status: {status} | Description: {description}")

def log_security_event(event_type, user_id=None, ip_address=None, details=""):
    """Log security events"""
    logger = logging.getLogger('security')
    logger.info(f"Event: {event_type} | User: {user_id} | IP: {ip_address} | Details: {details}")

def log_fraud_detection(user_id, transaction_amount, fraud_score, details=""):
    """Log fraud detection events"""
    logger = logging.getLogger('fraud')
    logger.warning(f"User: {user_id} | Amount: ₦{transaction_amount:,.2f} | Fraud Score: {fraud_score} | Details: {details}")
