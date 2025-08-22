import logging
from datetime import datetime, timedelta
from functools import wraps
from collections import defaultdict
import hashlib
import time

from flask import request, jsonify, session, g

logger = logging.getLogger('security')

# In-memory rate limiting (in production, use Redis)
rate_limit_storage = defaultdict(list)
failed_login_attempts = defaultdict(list)

class SecurityMiddleware:
    """Security middleware for rate limiting and request monitoring"""
    
    def __init__(self, app=None):
        self.app = app
        if app:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize security middleware with Flask app"""
        app.before_request(self.before_request)
        app.after_request(self.after_request)
    
    def before_request(self):
        """Process request before handling"""
        # Skip static files
        if request.endpoint and request.endpoint.startswith('static'):
            return
        
        # Get client IP
        client_ip = self.get_client_ip()
        g.client_ip = client_ip
        
        # Log request
        logger.info(f"Request: {request.method} {request.path} from {client_ip}")
        
        # Check rate limits
        if self.check_rate_limits(client_ip):
            logger.warning(f"Rate limit exceeded for IP: {client_ip}")
            return jsonify({'error': 'Rate limit exceeded'}), 429
    
    def after_request(self, response):
        """Process response after handling"""
        # Add security headers
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        # Log response
        if hasattr(g, 'client_ip'):
            logger.info(f"Response: {response.status_code} to {g.client_ip}")
        
        return response
    
    def get_client_ip(self):
        """Get real client IP address"""
        if request.headers.getlist("X-Forwarded-For"):
            return request.headers.getlist("X-Forwarded-For")[0].split(',')[0]
        elif request.headers.get('X-Real-IP'):
            return request.headers.get('X-Real-IP')
        else:
            return request.remote_addr
    
    def check_rate_limits(self, ip):
        """Check if IP has exceeded rate limits"""
        now = time.time()
        window = 60  # 1 minute window
        max_requests = 100  # Max requests per minute
        
        # Clean old entries
        rate_limit_storage[ip] = [
            timestamp for timestamp in rate_limit_storage[ip]
            if now - timestamp < window
        ]
        
        # Check if limit exceeded
        if len(rate_limit_storage[ip]) >= max_requests:
            return True
        
        # Add current request
        rate_limit_storage[ip].append(now)
        return False

def rate_limit(max_requests=10, window=60, per='ip'):
    """Decorator for rate limiting specific endpoints"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Get identifier
            if per == 'ip':
                identifier = request.remote_addr
            elif per == 'user' and 'user_id' in session:
                identifier = f"user_{session['user_id']}"
            else:
                identifier = request.remote_addr
            
            key = f"{f.__name__}_{identifier}"
            now = time.time()
            
            # Clean old entries
            rate_limit_storage[key] = [
                timestamp for timestamp in rate_limit_storage[key]
                if now - timestamp < window
            ]
            
            # Check limit
            if len(rate_limit_storage[key]) >= max_requests:
                logger.warning(f"Rate limit exceeded for {key}")
                return jsonify({'error': 'Too many requests'}), 429
            
            # Add request
            rate_limit_storage[key].append(now)
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def track_failed_login(ip, username):
    """Track failed login attempts"""
    now = datetime.utcnow()
    key = f"{ip}_{username}"
    
    # Clean old attempts (older than 30 minutes)
    cutoff = now - timedelta(minutes=30)
    failed_login_attempts[key] = [
        attempt for attempt in failed_login_attempts[key]
        if attempt > cutoff
    ]
    
    # Add new attempt
    failed_login_attempts[key].append(now)
    
    logger.warning(f"Failed login attempt for {username} from {ip}")

def is_account_locked(ip, username):
    """Check if account is locked due to failed attempts"""
    key = f"{ip}_{username}"
    now = datetime.utcnow()
    cutoff = now - timedelta(minutes=30)
    
    # Count recent failed attempts
    recent_attempts = [
        attempt for attempt in failed_login_attempts.get(key, [])
        if attempt > cutoff
    ]
    
    # Lock after 5 failed attempts in 30 minutes
    if len(recent_attempts) >= 5:
        logger.warning(f"Account locked for {username} from {ip} due to multiple failed attempts")
        return True
    
    return False

def clear_failed_login_attempts(ip, username):
    """Clear failed login attempts after successful login"""
    key = f"{ip}_{username}"
    if key in failed_login_attempts:
        del failed_login_attempts[key]

def generate_csrf_token():
    """Generate CSRF token"""
    if 'csrf_token' not in session:
        session['csrf_token'] = hashlib.md5(f"{session.get('user_id', '')}{time.time()}".encode()).hexdigest()
    return session['csrf_token']

def validate_csrf_token(token):
    """Validate CSRF token"""
    return token and session.get('csrf_token') == token

def require_csrf(f):
    """Decorator to require CSRF token for POST requests"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method == 'POST':
            token = request.form.get('csrf_token') or request.headers.get('X-CSRF-Token')
            if not validate_csrf_token(token):
                logger.warning(f"CSRF token validation failed from {request.remote_addr}")
                return jsonify({'error': 'Invalid CSRF token'}), 403
        return f(*args, **kwargs)
    return decorated_function

def log_security_event(event_type, user_id=None, details=""):
    """Log security events"""
    ip_address = request.remote_addr if request else None
    logger.info(f"Security Event: {event_type} | User: {user_id} | IP: {ip_address} | Details: {details}")

# Initialize middleware
security_middleware = SecurityMiddleware()
