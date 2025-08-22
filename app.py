import os
import logging
from datetime import datetime, timedelta

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_bcrypt import Bcrypt
from sqlalchemy.orm import DeclarativeBase
from werkzeug.middleware.proxy_fix import ProxyFix

from config import config
from logging_config import setup_logging
from security_middleware import security_middleware

# Setup logging
loggers = setup_logging()
logger = loggers['app']

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
jwt = JWTManager()
bcrypt = Bcrypt()

def create_app(config_name=None):
    """Application factory pattern"""
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')
    
    app = Flask(__name__)
    app.config.from_object(config.get(config_name, config['default']))
    
    # Enable proxy fix for proper IP detection
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    
    # Initialize extensions
    db.init_app(app)
    jwt.init_app(app)
    bcrypt.init_app(app)
    security_middleware.init_app(app)
    
    # Register blueprints
    from auth import auth_bp
    from user_routes import user_bp
    from admin_routes import admin_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(user_bp, url_prefix='/user')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    
    # Main route
    @app.route('/')
    def index():
        from flask import redirect, url_for
        return redirect(url_for('auth.login'))
    
    # Template filters
    @app.template_filter('current_year')
    def current_year_filter(s):
        return datetime.now().year
    
    @app.template_filter('currency')
    def currency_filter(amount):
        return f"₦{amount:,.2f}"
    
    # Template globals
    @app.context_processor
    def inject_globals():
        from security_middleware import generate_csrf_token
        return {
            'csrf_token': generate_csrf_token,
            'current_year': datetime.now().year
        }
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        logger.error(f"404 error: {error}")
        return "Page not found", 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"500 error: {error}")
        db.session.rollback()
        return "Internal server error", 500
    
    @app.errorhandler(429)
    def ratelimit_handler(e):
        logger.warning(f"Rate limit exceeded: {e}")
        return "Rate limit exceeded", 429
    
    # Initialize database and create admin user
    with app.app_context():
        # Import models to ensure tables are created
        import models
        db.create_all()
        
        # Create or update admin user
        from models import Admin
        admin = Admin.query.filter_by(email='admin@swiftpay.com').first()
        
        if admin:
            # Update existing admin with new secure credentials
            admin.username = 'swiftpay_admin'
            admin.password_hash = bcrypt.generate_password_hash('SwiftPay2024!Admin').decode('utf-8')
            db.session.commit()
            logger.info("Admin credentials updated: username=swiftpay_admin")
        else:
            # Create new admin user
            admin = Admin()
            admin.username = 'swiftpay_admin'
            admin.email = 'admin@swiftpay.com'
            admin.password_hash = bcrypt.generate_password_hash('SwiftPay2024!Admin').decode('utf-8')
            db.session.add(admin)
            db.session.commit()
            logger.info("Secure admin user created: username=swiftpay_admin")
    
    return app

# Create app instance
app = create_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
