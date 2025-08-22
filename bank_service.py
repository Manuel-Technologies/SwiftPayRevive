import os
import requests
import logging
from typing import Dict, Optional
from decimal import Decimal

logger = logging.getLogger(__name__)

class BankService:
    """Service for bank integrations using Paystack API"""
    
    def __init__(self):
        self.api_key = os.environ.get('BANK_API_KEY')
        self.base_url = os.environ.get('BANK_API_BASE_URL', 'https://api.paystack.co')
        self.headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        if not self.api_key:
            logger.warning("Bank API key not configured. Bank functionality will be limited.")
    
    def verify_account_number(self, account_number: str, bank_code: str) -> Optional[Dict]:
        """Verify bank account details"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            url = f"{self.base_url}/bank/resolve"
            params = {
                'account_number': account_number,
                'bank_code': bank_code
            }
            
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            
            data = response.json()
            if data.get('status'):
                return {
                    'account_name': data['data']['account_name'],
                    'account_number': data['data']['account_number'],
                    'bank_id': data['data']['bank_id']
                }
            else:
                logger.error(f"Account verification failed: {data.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Account verification error: {str(e)}")
            return None
    
    def get_banks(self) -> Optional[list]:
        """Get list of supported banks"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            url = f"{self.base_url}/bank"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            data = response.json()
            if data.get('status'):
                return data['data']
            else:
                logger.error(f"Failed to fetch banks: {data.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Error fetching banks: {str(e)}")
            return None
    
    def create_transfer_recipient(self, account_name: str, account_number: str, bank_code: str) -> Optional[str]:
        """Create a transfer recipient"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            url = f"{self.base_url}/transferrecipient"
            data = {
                'type': 'nuban',
                'name': account_name,
                'account_number': account_number,
                'bank_code': bank_code,
                'currency': 'NGN'
            }
            
            response = requests.post(url, headers=self.headers, json=data)
            response.raise_for_status()
            
            result = response.json()
            if result.get('status'):
                return result['data']['recipient_code']
            else:
                logger.error(f"Failed to create transfer recipient: {result.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Error creating transfer recipient: {str(e)}")
            return None
    
    def initiate_transfer(self, amount: float, recipient_code: str, reason: str = "") -> Optional[Dict]:
        """Initiate bank transfer"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            # Convert to kobo (Paystack uses kobo)
            amount_kobo = int(amount * 100)
            
            url = f"{self.base_url}/transfer"
            data = {
                'source': 'balance',
                'amount': amount_kobo,
                'recipient': recipient_code,
                'reason': reason or 'SwiftPay withdrawal'
            }
            
            response = requests.post(url, headers=self.headers, json=data)
            response.raise_for_status()
            
            result = response.json()
            if result.get('status'):
                return {
                    'transfer_code': result['data']['transfer_code'],
                    'reference': result['data']['reference'],
                    'status': result['data']['status']
                }
            else:
                logger.error(f"Transfer failed: {result.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Transfer error: {str(e)}")
            return None
    
    def verify_transfer(self, transfer_code: str) -> Optional[Dict]:
        """Verify transfer status"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            url = f"{self.base_url}/transfer/{transfer_code}"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            result = response.json()
            if result.get('status'):
                transfer_data = result['data']
                return {
                    'status': transfer_data['status'],
                    'reference': transfer_data['reference'],
                    'amount': transfer_data['amount'] / 100,  # Convert from kobo
                    'recipient': transfer_data['recipient']['name'],
                    'created_at': transfer_data['createdAt'],
                    'updated_at': transfer_data['updatedAt']
                }
            else:
                logger.error(f"Transfer verification failed: {result.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Transfer verification error: {str(e)}")
            return None
    
    def create_payment_page(self, email: str, amount: float, callback_url: str = "") -> Optional[str]:
        """Create payment page for deposits"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            # Convert to kobo
            amount_kobo = int(amount * 100)
            
            url = f"{self.base_url}/transaction/initialize"
            data = {
                'email': email,
                'amount': amount_kobo,
                'currency': 'NGN',
                'callback_url': callback_url
            }
            
            response = requests.post(url, headers=self.headers, json=data)
            response.raise_for_status()
            
            result = response.json()
            if result.get('status'):
                return result['data']['authorization_url']
            else:
                logger.error(f"Payment page creation failed: {result.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Payment page creation error: {str(e)}")
            return None
    
    def verify_payment(self, reference: str) -> Optional[Dict]:
        """Verify payment status"""
        if not self.api_key:
            logger.error("Bank API key not configured")
            return None
        
        try:
            url = f"{self.base_url}/transaction/verify/{reference}"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            result = response.json()
            if result.get('status'):
                transaction_data = result['data']
                return {
                    'status': transaction_data['status'],
                    'reference': transaction_data['reference'],
                    'amount': transaction_data['amount'] / 100,  # Convert from kobo
                    'currency': transaction_data['currency'],
                    'customer_email': transaction_data['customer']['email'],
                    'paid_at': transaction_data['paid_at']
                }
            else:
                logger.error(f"Payment verification failed: {result.get('message')}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Bank API request failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Payment verification error: {str(e)}")
            return None

# Global bank service instance
bank_service = BankService()
