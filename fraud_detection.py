import logging
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
from collections import defaultdict

logger = logging.getLogger('fraud')

class FraudDetectionService:
    """Advanced fraud detection and risk assessment"""
    
    def __init__(self):
        self.risk_thresholds = {
            'low': 30,
            'medium': 50,
            'high': 70,
            'critical': 85
        }
        
        # Suspicious patterns
        self.suspicious_amounts = [1000, 5000, 10000, 50000, 100000]  # Common fraud amounts
        self.max_daily_transactions = 20
        self.max_daily_amount = 500000
        self.max_hourly_transactions = 10
        
    def assess_transaction_risk(self, user, transaction_amount: float, transaction_type: str, recipient_id: int = None) -> Dict:
        """Comprehensive risk assessment for transactions"""
        
        risk_score = 0
        risk_factors = []
        
        # 1. Amount-based risk
        amount_risk, amount_factors = self._assess_amount_risk(transaction_amount, user.balance)
        risk_score += amount_risk
        risk_factors.extend(amount_factors)
        
        # 2. Frequency-based risk
        frequency_risk, frequency_factors = self._assess_frequency_risk(user.id)
        risk_score += frequency_risk
        risk_factors.extend(frequency_factors)
        
        # 3. Behavioral risk
        behavior_risk, behavior_factors = self._assess_behavioral_risk(user, transaction_amount, transaction_type)
        risk_score += behavior_risk
        risk_factors.extend(behavior_factors)
        
        # 4. Account-specific risk
        account_risk, account_factors = self._assess_account_risk(user)
        risk_score += account_risk
        risk_factors.extend(account_factors)
        
        # 5. Network risk (if transferring to another user)
        if recipient_id:
            network_risk, network_factors = self._assess_network_risk(user.id, recipient_id, transaction_amount)
            risk_score += network_risk
            risk_factors.extend(network_factors)
        
        # Determine risk level
        risk_level = self._determine_risk_level(risk_score)
        
        # Log high-risk transactions
        if risk_score >= self.risk_thresholds['medium']:
            logger.warning(
                f"High-risk transaction detected - User: {user.id}, Amount: ₦{transaction_amount:,.2f}, "
                f"Risk Score: {risk_score}, Factors: {', '.join(risk_factors)}"
            )
        
        return {
            'risk_score': min(risk_score, 100),  # Cap at 100
            'risk_level': risk_level,
            'risk_factors': risk_factors,
            'requires_review': risk_score >= self.risk_thresholds['high'],
            'blocked': risk_score >= self.risk_thresholds['critical']
        }
    
    def _assess_amount_risk(self, amount: float, user_balance: float) -> Tuple[int, List[str]]:
        """Assess risk based on transaction amount"""
        risk_score = 0
        factors = []
        
        # Large amount risk
        if amount > 100000:
            risk_score += 30
            factors.append("Very large transaction amount")
        elif amount > 50000:
            risk_score += 20
            factors.append("Large transaction amount")
        elif amount > 20000:
            risk_score += 10
            factors.append("Moderate transaction amount")
        
        # Suspicious round amounts
        if amount in self.suspicious_amounts:
            risk_score += 15
            factors.append("Suspicious round amount")
        
        # Balance vs transaction ratio
        if user_balance > 0:
            ratio = amount / user_balance
            if ratio > 0.9:  # More than 90% of balance
                risk_score += 25
                factors.append("Transaction uses most of available balance")
            elif ratio > 0.5:  # More than 50% of balance
                risk_score += 15
                factors.append("Transaction uses significant portion of balance")
        
        return risk_score, factors
    
    def _assess_frequency_risk(self, user_id: int) -> Tuple[int, List[str]]:
        """Assess risk based on transaction frequency"""
        from models import Transaction
        
        risk_score = 0
        factors = []
        
        now = datetime.utcnow()
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(days=1)
        
        # Transactions in the last hour
        hourly_count = Transaction.query.filter(
            Transaction.from_user_id == user_id,
            Transaction.created_at >= hour_ago
        ).count()
        
        if hourly_count > self.max_hourly_transactions:
            risk_score += 40
            factors.append(f"Too many transactions in the last hour ({hourly_count})")
        elif hourly_count > 7:
            risk_score += 25
            factors.append(f"High transaction frequency in the last hour ({hourly_count})")
        elif hourly_count > 5:
            risk_score += 15
            factors.append(f"Moderate transaction frequency in the last hour ({hourly_count})")
        
        # Transactions in the last day
        daily_count = Transaction.query.filter(
            Transaction.from_user_id == user_id,
            Transaction.created_at >= day_ago
        ).count()
        
        if daily_count > self.max_daily_transactions:
            risk_score += 30
            factors.append(f"Too many transactions today ({daily_count})")
        elif daily_count > 15:
            risk_score += 20
            factors.append(f"High transaction frequency today ({daily_count})")
        
        # Daily amount total
        from app import db
        daily_amount = db.session.query(db.func.sum(Transaction.amount)).filter(
            Transaction.from_user_id == user_id,
            Transaction.created_at >= day_ago,
            Transaction.status == 'completed'
        ).scalar() or 0
        
        if daily_amount > self.max_daily_amount:
            risk_score += 35
            factors.append(f"Daily transaction volume too high (₦{daily_amount:,.2f})")
        elif daily_amount > 200000:
            risk_score += 25
            factors.append(f"High daily transaction volume (₦{daily_amount:,.2f})")
        
        return risk_score, factors
    
    def _assess_behavioral_risk(self, user, amount: float, transaction_type: str) -> Tuple[int, List[str]]:
        """Assess risk based on user behavior patterns"""
        from models import Transaction
        from app import db
        
        risk_score = 0
        factors = []
        
        # Get user's transaction history (last 30 days)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        recent_transactions = Transaction.query.filter(
            Transaction.from_user_id == user.id,
            Transaction.created_at >= thirty_days_ago,
            Transaction.status == 'completed'
        ).all()
        
        if recent_transactions:
            # Calculate average transaction amount
            avg_amount = sum(txn.amount for txn in recent_transactions) / len(recent_transactions)
            
            # Unusual amount compared to user's pattern
            if amount > avg_amount * 10:
                risk_score += 30
                factors.append("Transaction amount significantly higher than usual pattern")
            elif amount > avg_amount * 5:
                risk_score += 20
                factors.append("Transaction amount much higher than usual")
            elif amount > avg_amount * 3:
                risk_score += 10
                factors.append("Transaction amount higher than usual")
        
        # Time-based patterns
        current_hour = datetime.utcnow().hour
        if current_hour < 6 or current_hour > 23:  # Late night/early morning
            risk_score += 15
            factors.append("Transaction at unusual time (late night/early morning)")
        
        return risk_score, factors
    
    def _assess_account_risk(self, user) -> Tuple[int, List[str]]:
        """Assess risk based on account characteristics"""
        risk_score = 0
        factors = []
        
        # New account risk
        account_age = datetime.utcnow() - user.created_at
        if account_age.days < 1:
            risk_score += 30
            factors.append("Very new account (less than 1 day)")
        elif account_age.days < 7:
            risk_score += 20
            factors.append("New account (less than 1 week)")
        elif account_age.days < 30:
            risk_score += 10
            factors.append("Relatively new account (less than 1 month)")
        
        # Low balance risk for large transactions
        if user.balance < 1000:
            risk_score += 15
            factors.append("Low account balance")
        
        return risk_score, factors
    
    def _assess_network_risk(self, sender_id: int, recipient_id: int, amount: float) -> Tuple[int, List[str]]:
        """Assess risk based on transaction network patterns"""
        from models import Transaction
        
        risk_score = 0
        factors = []
        
        # Check if users have transacted before
        previous_transactions = Transaction.query.filter(
            ((Transaction.from_user_id == sender_id) & (Transaction.to_user_id == recipient_id)) |
            ((Transaction.from_user_id == recipient_id) & (Transaction.to_user_id == sender_id))
        ).count()
        
        if previous_transactions == 0:
            risk_score += 15
            factors.append("First-time transaction between users")
        
        # Check for rapid back-and-forth transactions (potential money laundering)
        recent_reverse = Transaction.query.filter(
            Transaction.from_user_id == recipient_id,
            Transaction.to_user_id == sender_id,
            Transaction.created_at >= datetime.utcnow() - timedelta(hours=24)
        ).first()
        
        if recent_reverse and abs(recent_reverse.amount - amount) < amount * 0.1:  # Similar amounts
            risk_score += 40
            factors.append("Potential circular transaction pattern detected")
        
        return risk_score, factors
    
    def _determine_risk_level(self, risk_score: int) -> str:
        """Determine risk level based on score"""
        if risk_score >= self.risk_thresholds['critical']:
            return 'critical'
        elif risk_score >= self.risk_thresholds['high']:
            return 'high'
        elif risk_score >= self.risk_thresholds['medium']:
            return 'medium'
        elif risk_score >= self.risk_thresholds['low']:
            return 'low'
        else:
            return 'minimal'
    
    def check_velocity_limits(self, user_id: int) -> Dict:
        """Check if user has exceeded velocity limits"""
        from models import Transaction
        
        now = datetime.utcnow()
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(days=1)
        
        # Hourly limits
        hourly_count = Transaction.query.filter(
            Transaction.from_user_id == user_id,
            Transaction.created_at >= hour_ago
        ).count()
        
        # Daily limits
        daily_count = Transaction.query.filter(
            Transaction.from_user_id == user_id,
            Transaction.created_at >= day_ago
        ).count()
        
        violations = []
        if hourly_count >= self.max_hourly_transactions:
            violations.append("Hourly transaction limit exceeded")
        if daily_count >= self.max_daily_transactions:
            violations.append("Daily transaction limit exceeded")
        
        return {
            'violations': violations,
            'hourly_count': hourly_count,
            'daily_count': daily_count,
            'blocked': len(violations) > 0
        }

# Global fraud detection service
fraud_service = FraudDetectionService()
