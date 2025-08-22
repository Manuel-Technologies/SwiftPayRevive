import io
import logging
from datetime import datetime
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

logger = logging.getLogger(__name__)

class PDFService:
    """Service for generating PDF receipts and reports"""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom styles for PDF generation"""
        # Header style
        self.styles.add(ParagraphStyle(
            name='CustomHeader',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#2c5aa0'),
            alignment=TA_CENTER,
            spaceAfter=30
        ))
        
        # Subheader style
        self.styles.add(ParagraphStyle(
            name='CustomSubHeader',
            parent=self.styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor('#2c5aa0'),
            alignment=TA_LEFT,
            spaceBefore=20,
            spaceAfter=12
        ))
        
        # Receipt info style
        self.styles.add(ParagraphStyle(
            name='ReceiptInfo',
            parent=self.styles['Normal'],
            fontSize=12,
            alignment=TA_LEFT,
            spaceAfter=6
        ))
        
        # Amount style
        self.styles.add(ParagraphStyle(
            name='Amount',
            parent=self.styles['Normal'],
            fontSize=14,
            textColor=colors.HexColor('#28a745'),
            alignment=TA_RIGHT,
            spaceBefore=10,
            spaceAfter=10
        ))
    
    def generate_transaction_receipt(self, transaction_data: dict) -> bytes:
        """Generate PDF receipt for a transaction"""
        try:
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(
                buffer,
                pagesize=A4,
                rightMargin=72,
                leftMargin=72,
                topMargin=72,
                bottomMargin=18
            )
            
            # Build the story (content)
            story = []
            
            # Header
            story.append(Paragraph("SwiftPay", self.styles['CustomHeader']))
            story.append(Paragraph("Transaction Receipt", self.styles['CustomSubHeader']))
            story.append(Spacer(1, 12))
            
            # Receipt details table
            receipt_data = [
                ['Transaction ID:', transaction_data.get('transaction_id', 'N/A')],
                ['Date:', transaction_data.get('date', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))],
                ['Type:', transaction_data.get('type', 'N/A').title()],
                ['Status:', transaction_data.get('status', 'N/A').title()],
            ]
            
            # Add sender/recipient info based on transaction type
            if transaction_data.get('sender'):
                receipt_data.append(['From:', transaction_data['sender']])
            if transaction_data.get('recipient'):
                receipt_data.append(['To:', transaction_data['recipient']])
            if transaction_data.get('recipient_account'):
                receipt_data.append(['Recipient Account:', transaction_data['recipient_account']])
            if transaction_data.get('description'):
                receipt_data.append(['Description:', transaction_data['description']])
            
            # Amount (highlighted)
            receipt_data.append(['', ''])  # Empty row for spacing
            receipt_data.append(['Amount:', f"₦{transaction_data.get('amount', 0):,.2f}"])
            
            # Create table
            receipt_table = Table(receipt_data, colWidths=[2*inch, 4*inch])
            receipt_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 12),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                # Highlight amount row
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#f8f9fa')),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, -1), (-1, -1), 14),
                ('TEXTCOLOR', (1, -1), (1, -1), colors.HexColor('#28a745')),
            ]))
            
            story.append(receipt_table)
            story.append(Spacer(1, 30))
            
            # Additional notes
            if transaction_data.get('status', '').lower() == 'completed':
                story.append(Paragraph(
                    "✓ Transaction completed successfully",
                    ParagraphStyle(
                        name='Success',
                        parent=self.styles['Normal'],
                        textColor=colors.HexColor('#28a745'),
                        fontSize=12,
                        alignment=TA_CENTER
                    )
                ))
            
            story.append(Spacer(1, 30))
            
            # Footer
            footer_text = """
            <para alignment="center" fontSize="10" textColor="#666666">
            This is a computer-generated receipt.<br/>
            For support, contact: support@swiftpay.com<br/>
            Generated on: {}<br/>
            SwiftPay - Fast, Secure, Reliable
            </para>
            """.format(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            
            story.append(Paragraph(footer_text, self.styles['Normal']))
            
            # Build PDF
            doc.build(story)
            
            # Get PDF bytes
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            logger.info(f"PDF receipt generated for transaction {transaction_data.get('transaction_id', 'N/A')}")
            return pdf_bytes
            
        except Exception as e:
            logger.error(f"Failed to generate PDF receipt: {str(e)}")
            return None
    
    def generate_account_statement(self, user_data: dict, transactions: list, start_date: str, end_date: str) -> bytes:
        """Generate PDF account statement"""
        try:
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(
                buffer,
                pagesize=A4,
                rightMargin=36,
                leftMargin=36,
                topMargin=36,
                bottomMargin=18
            )
            
            story = []
            
            # Header
            story.append(Paragraph("SwiftPay", self.styles['CustomHeader']))
            story.append(Paragraph("Account Statement", self.styles['CustomSubHeader']))
            story.append(Spacer(1, 12))
            
            # Account information
            account_info = [
                ['Account Holder:', user_data.get('username', 'N/A')],
                ['Account Number:', user_data.get('account_number', 'N/A')],
                ['Statement Period:', f"{start_date} to {end_date}"],
                ['Current Balance:', f"₦{user_data.get('balance', 0):,.2f}"],
                ['Generated On:', datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
            ]
            
            account_table = Table(account_info, colWidths=[2*inch, 4*inch])
            account_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ]))
            
            story.append(account_table)
            story.append(Spacer(1, 20))
            
            # Transactions header
            story.append(Paragraph("Transaction History", self.styles['CustomSubHeader']))
            
            if transactions:
                # Transaction table headers
                transaction_data = [
                    ['Date', 'Type', 'Description', 'Amount', 'Status']
                ]
                
                # Add transaction rows
                for txn in transactions:
                    transaction_data.append([
                        txn.get('date', ''),
                        txn.get('type', '').title(),
                        txn.get('description', '')[:30] + ('...' if len(txn.get('description', '')) > 30 else ''),
                        f"₦{txn.get('amount', 0):,.2f}",
                        txn.get('status', '').title()
                    ])
                
                # Create transactions table
                transactions_table = Table(transaction_data, colWidths=[1.2*inch, 1*inch, 2.5*inch, 1*inch, 0.8*inch])
                transactions_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c5aa0')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (3, 0), (3, -1), 'RIGHT'),  # Amount column
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('FONTSIZE', (0, 1), (-1, -1), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ]))
                
                story.append(transactions_table)
            else:
                story.append(Paragraph("No transactions found for the selected period.", self.styles['Normal']))
            
            story.append(Spacer(1, 30))
            
            # Footer
            footer_text = """
            <para alignment="center" fontSize="8" textColor="#666666">
            This statement is computer-generated and requires no signature.<br/>
            For inquiries, contact: support@swiftpay.com | www.swiftpay.com<br/>
            SwiftPay is a registered financial service provider.
            </para>
            """
            story.append(Paragraph(footer_text, self.styles['Normal']))
            
            # Build PDF
            doc.build(story)
            
            # Get PDF bytes
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            logger.info(f"PDF statement generated for user {user_data.get('username', 'N/A')}")
            return pdf_bytes
            
        except Exception as e:
            logger.error(f"Failed to generate PDF statement: {str(e)}")
            return None

# Global PDF service instance
pdf_service = PDFService()
