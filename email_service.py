import os
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime

logger = logging.getLogger(__name__)

class EmailService:
    """Service for sending emails"""
    
    def __init__(self):
        self.smtp_server = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
        self.smtp_port = int(os.environ.get('MAIL_PORT', 587))
        self.use_tls = os.environ.get('MAIL_USE_TLS', 'true').lower() in ['true', 'on', '1']
        self.username = os.environ.get('MAIL_USERNAME')
        self.password = os.environ.get('MAIL_PASSWORD')
        self.default_sender = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@swiftpay.com')
        
        if not all([self.username, self.password]):
            logger.warning("Email credentials not configured. Email functionality will be limited.")
    
    def send_welcome_email(self, recipient_email: str, username: str, account_number: str) -> bool:
        """Send welcome email to new users"""
        subject = "Welcome to SwiftPay - Your Account is Ready!"
        
        html_body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2c5aa0;">Welcome to SwiftPay, {username}!</h2>
                
                <p>Your SwiftPay account has been successfully created. You can now enjoy fast, secure, and reliable financial services.</p>
                
                <div style="background-color: #f8f9fa; padding: 20px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="color: #2c5aa0; margin-top: 0;">Your Account Details</h3>
                    <p><strong>Account Number:</strong> {account_number}</p>
                    <p><strong>Username:</strong> {username}</p>
                </div>
                
                <h3 style="color: #2c5aa0;">What you can do with SwiftPay:</h3>
                <ul>
                    <li>Send money instantly to other SwiftPay users</li>
                    <li>Add funds to your account</li>
                    <li>Withdraw money to your bank account</li>
                    <li>Refer friends and earn bonuses</li>
                    <li>Track all your transactions</li>
                </ul>
                
                <p style="margin-top: 30px;">If you have any questions, please don't hesitate to contact our support team.</p>
                
                <div style="border-top: 1px solid #ddd; padding-top: 20px; margin-top: 30px; font-size: 12px; color: #666;">
                    <p>Best regards,<br>The SwiftPay Team</p>
                    <p>This is an automated message. Please do not reply to this email.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return self._send_email(recipient_email, subject, html_body)
    
    def send_transaction_receipt(self, recipient_email: str, transaction_data: dict, pdf_attachment: bytes = None) -> bool:
        """Send transaction receipt via email"""
        subject = f"SwiftPay Transaction Receipt - {transaction_data.get('transaction_id', 'N/A')}"
        
        html_body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2c5aa0;">Transaction Receipt</h2>
                
                <div style="background-color: #f8f9fa; padding: 20px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="color: #2c5aa0; margin-top: 0;">Transaction Details</h3>
                    <p><strong>Transaction ID:</strong> {transaction_data.get('transaction_id', 'N/A')}</p>
                    <p><strong>Type:</strong> {transaction_data.get('type', 'N/A').title()}</p>
                    <p><strong>Amount:</strong> ₦{transaction_data.get('amount', 0):,.2f}</p>
                    <p><strong>Status:</strong> <span style="color: green;">{transaction_data.get('status', 'N/A').title()}</span></p>
                    <p><strong>Date:</strong> {transaction_data.get('date', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</p>
                    {f'<p><strong>Recipient:</strong> {transaction_data.get("recipient", "")}</p>' if transaction_data.get("recipient") else ''}
                    {f'<p><strong>Description:</strong> {transaction_data.get("description", "")}</p>' if transaction_data.get("description") else ''}
                </div>
                
                <p>Thank you for using SwiftPay. Your transaction has been processed successfully.</p>
                
                <div style="border-top: 1px solid #ddd; padding-top: 20px; margin-top: 30px; font-size: 12px; color: #666;">
                    <p>Best regards,<br>The SwiftPay Team</p>
                    <p>This is an automated message. Please do not reply to this email.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return self._send_email(recipient_email, subject, html_body, pdf_attachment)
    
    def send_security_alert(self, recipient_email: str, alert_type: str, details: str) -> bool:
        """Send security alert email"""
        subject = f"SwiftPay Security Alert - {alert_type}"
        
        html_body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #dc3545;">Security Alert</h2>
                
                <div style="background-color: #f8d7da; border: 1px solid #f5c6cb; padding: 20px; border-radius: 5px; margin: 20px 0;">
                    <h3 style="color: #721c24; margin-top: 0;">{alert_type}</h3>
                    <p>{details}</p>
                    <p><strong>Date:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
                </div>
                
                <p><strong>What to do:</strong></p>
                <ul>
                    <li>If this was you, no action is needed</li>
                    <li>If this wasn't you, please contact our support team immediately</li>
                    <li>Change your password as a precautionary measure</li>
                </ul>
                
                <p style="color: #dc3545;"><strong>Never share your login credentials with anyone.</strong></p>
                
                <div style="border-top: 1px solid #ddd; padding-top: 20px; margin-top: 30px; font-size: 12px; color: #666;">
                    <p>Best regards,<br>The SwiftPay Security Team</p>
                    <p>This is an automated message. Please do not reply to this email.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return self._send_email(recipient_email, subject, html_body)
    
    def _send_email(self, recipient: str, subject: str, html_body: str, attachment: bytes = None) -> bool:
        """Send email with optional attachment"""
        if not all([self.username, self.password]):
            logger.error("Email credentials not configured")
            return False
        
        try:
            msg = MIMEMultipart('alternative')
            msg['From'] = self.default_sender
            msg['To'] = recipient
            msg['Subject'] = subject
            
            # Add HTML body
            html_part = MIMEText(html_body, 'html')
            msg.attach(html_part)
            
            # Add PDF attachment if provided
            if attachment:
                pdf_part = MIMEBase('application', 'octet-stream')
                pdf_part.set_payload(attachment)
                encoders.encode_base64(pdf_part)
                pdf_part.add_header(
                    'Content-Disposition',
                    'attachment; filename="transaction_receipt.pdf"'
                )
                msg.attach(pdf_part)
            
            # Send email
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            if self.use_tls:
                server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)
            server.quit()
            
            logger.info(f"Email sent successfully to {recipient}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email: {str(e)}")
            return False

# Global email service instance
email_service = EmailService()
