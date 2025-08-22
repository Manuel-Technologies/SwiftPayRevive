import os
import logging
from twilio.rest import Client
from twilio.base.exceptions import TwilioException

logger = logging.getLogger(__name__)

class SMSService:
    """Service for sending SMS messages via Twilio"""
    
    def __init__(self):
        self.account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
        self.auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
        self.phone_number = os.environ.get("TWILIO_PHONE_NUMBER")
        
        if not all([self.account_sid, self.auth_token, self.phone_number]):
            logger.warning("Twilio credentials not fully configured. SMS functionality will be limited.")
            self.client = None
        else:
            self.client = Client(self.account_sid, self.auth_token)
    
    def send_otp(self, phone_number: str, otp_code: str, purpose: str = "verification") -> bool:
        """Send OTP via SMS"""
        if not self.client:
            logger.error("Twilio client not initialized")
            return False
        
        try:
            # Format Nigerian phone number
            formatted_number = self._format_phone_number(phone_number)
            
            message_body = f"Your SwiftPay {purpose} code is: {otp_code}. Valid for 10 minutes. Do not share with anyone."
            
            message = self.client.messages.create(
                body=message_body,
                from_=self.phone_number,
                to=formatted_number
            )
            
            logger.info(f"SMS sent successfully. SID: {message.sid}")
            return True
            
        except TwilioException as e:
            logger.error(f"Failed to send SMS: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending SMS: {str(e)}")
            return False
    
    def send_transaction_alert(self, phone_number: str, transaction_type: str, amount: float, balance: float) -> bool:
        """Send transaction alert via SMS"""
        if not self.client:
            logger.error("Twilio client not initialized")
            return False
        
        try:
            formatted_number = self._format_phone_number(phone_number)
            
            message_body = f"SwiftPay Alert: {transaction_type.title()} of ₦{amount:,.2f} successful. Balance: ₦{balance:,.2f}"
            
            message = self.client.messages.create(
                body=message_body,
                from_=self.phone_number,
                to=formatted_number
            )
            
            logger.info(f"Transaction alert sent. SID: {message.sid}")
            return True
            
        except TwilioException as e:
            logger.error(f"Failed to send transaction alert: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending transaction alert: {str(e)}")
            return False
    
    def send_security_alert(self, phone_number: str, alert_type: str, details: str = "") -> bool:
        """Send security alert via SMS"""
        if not self.client:
            logger.error("Twilio client not initialized")
            return False
        
        try:
            formatted_number = self._format_phone_number(phone_number)
            
            message_body = f"SwiftPay Security Alert: {alert_type}. {details} If this wasn't you, contact support immediately."
            
            message = self.client.messages.create(
                body=message_body,
                from_=self.phone_number,
                to=formatted_number
            )
            
            logger.info(f"Security alert sent. SID: {message.sid}")
            return True
            
        except TwilioException as e:
            logger.error(f"Failed to send security alert: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending security alert: {str(e)}")
            return False
    
    def _format_phone_number(self, phone_number: str) -> str:
        """Format Nigerian phone number for international use"""
        # Remove any non-digit characters
        clean_number = ''.join(filter(str.isdigit, phone_number))
        
        # Handle Nigerian phone numbers
        if clean_number.startswith('0'):
            # Replace leading 0 with +234
            return f"+234{clean_number[1:]}"
        elif clean_number.startswith('234'):
            # Add + if missing
            return f"+{clean_number}"
        elif len(clean_number) == 10:
            # Assume it's a Nigerian number without country code
            return f"+234{clean_number}"
        else:
            # Return as is if already formatted
            return phone_number

# Global SMS service instance
sms_service = SMSService()
