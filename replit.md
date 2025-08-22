# SwiftPay - Nigerian Fintech Application

## Overview

SwiftPay is a Flask-based fintech application designed for the Nigerian market, providing secure digital wallet services, money transfers, and financial management. The application features user authentication, transaction processing, admin management, fraud detection, and integration with external services like SMS and banking APIs. It's built with a focus on security, scalability, and user experience.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Framework
- **Flask Application Factory Pattern**: Modular design using blueprints for authentication (`auth.py`), user routes (`user_routes.py`), and admin routes (`admin_routes.py`)
- **SQLAlchemy ORM**: Database abstraction layer with declarative base models for users, transactions, and administrative data
- **Security-First Design**: Comprehensive security middleware with rate limiting, CSRF protection, and fraud detection

### Database Schema
- **User Management**: User accounts with wallet balances, referral systems, and account verification
- **Transaction System**: Complete transaction lifecycle with multiple types (transfer, deposit, withdrawal, referral bonuses)
- **Administrative Models**: Admin accounts, audit logs, and system monitoring
- **Security Models**: OTP verification, failed login tracking, and account locking mechanisms

### Authentication & Authorization
- **JWT Token Management**: Secure session handling with configurable expiration
- **Role-Based Access Control**: Separate admin and user authentication flows
- **Multi-Factor Authentication**: OTP verification for sensitive operations
- **Account Security**: Failed login tracking, account locking, and rate limiting

### Security Architecture
- **Fraud Detection Service**: Real-time risk assessment based on transaction patterns, amounts, and user behavior
- **Rate Limiting**: Request throttling to prevent abuse and automated attacks
- **Comprehensive Logging**: Separate logs for transactions, security events, and general application activity
- **Input Validation**: Server-side validation for all user inputs and financial data

### Financial Services
- **Digital Wallet System**: User balance management with transaction history
- **Money Transfer**: Internal transfers between SwiftPay users with fee calculation
- **Deposit/Withdrawal**: Integration with external banking systems
- **Referral Program**: Automated bonus system for user referrals

### User Interface
- **Responsive Design**: Bootstrap-based frontend with dark theme support
- **Progressive Enhancement**: JavaScript-enhanced UX with fallback support
- **Template Architecture**: Jinja2 templates with modular base templates
- **Real-time Updates**: Dashboard with live balance and transaction updates

## External Dependencies

### Communication Services
- **Twilio SMS**: OTP delivery and transaction notifications via SMS
- **Email Service**: SMTP-based email notifications for account events and receipts
- **PDF Generation**: ReportLab for transaction receipts and account statements

### Banking Integration
- **Paystack API**: Nigerian payment gateway for bank account verification and transactions
- **Bank Account Validation**: Real-time verification of Nigerian bank account details

### Infrastructure Services
- **Redis**: Rate limiting and session storage (configurable)
- **SQLite/PostgreSQL**: Database backend with connection pooling
- **File Storage**: Local file system for logs and generated documents

### Development & Monitoring
- **Flask Extensions**: JWT, Bcrypt, SQLAlchemy for core functionality
- **Logging Framework**: Rotating file handlers with structured logging
- **Configuration Management**: Environment-based configuration with development/production profiles

### Security Integrations
- **CSRF Protection**: Form-based request validation
- **Password Hashing**: Bcrypt for secure password storage
- **Session Security**: Secure session management with configurable timeouts