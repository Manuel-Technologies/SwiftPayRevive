/**
 * SwiftPay Application JavaScript
 * Main application logic and utilities
 */

// Global application object
window.SwiftPay = {
    // Configuration
    config: {
        apiBaseUrl: '/api',
        csrfToken: window.csrfToken || '',
        autoRefreshInterval: 30000, // 30 seconds
        notificationDuration: 5000, // 5 seconds
    },
    
    // State management
    state: {
        isOnline: navigator.onLine,
        lastUpdate: new Date(),
        pendingRequests: new Set(),
    },
    
    // Utility functions
    utils: {},
    
    // UI components
    ui: {},
    
    // API handling
    api: {},
    
    // Real-time features
    realtime: {},
    
    // Security features
    security: {},
    
    // Initialize application
    init: function() {
        this.setupEventListeners();
        this.initializeComponents();
        this.startRealTimeUpdates();
        this.setupSecurity();
        console.log('SwiftPay application initialized');
    }
};

// Utility Functions
SwiftPay.utils = {
    // Format currency
    formatCurrency: function(amount) {
        return new Intl.NumberFormat('en-NG', {
            style: 'currency',
            currency: 'NGN',
            minimumFractionDigits: 2
        }).format(amount);
    },
    
    // Format date
    formatDate: function(date, options = {}) {
        const defaultOptions = {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        };
        return new Date(date).toLocaleDateString('en-NG', {...defaultOptions, ...options});
    },
    
    // Debounce function
    debounce: function(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    },
    
    // Throttle function
    throttle: function(func, limit) {
        let inThrottle;
        return function() {
            const args = arguments;
            const context = this;
            if (!inThrottle) {
                func.apply(context, args);
                inThrottle = true;
                setTimeout(() => inThrottle = false, limit);
            }
        };
    },
    
    // Generate random ID
    generateId: function() {
        return Math.random().toString(36).substr(2, 9);
    },
    
    // Copy to clipboard
    copyToClipboard: function(text) {
        if (navigator.clipboard) {
            return navigator.clipboard.writeText(text);
        } else {
            // Fallback for older browsers
            const textArea = document.createElement('textarea');
            textArea.value = text;
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            const successful = document.execCommand('copy');
            document.body.removeChild(textArea);
            return Promise.resolve(successful);
        }
    },
    
    // Validate Nigerian phone number
    validatePhoneNumber: function(phone) {
        const cleanPhone = phone.replace(/\D/g, '');
        const patterns = [
            /^0[7-9][0-1]\d{8}$/,    // 0701234567
            /^234[7-9][0-1]\d{8}$/,  // 2347012345678
            /^[7-9][0-1]\d{8}$/      // 7012345678
        ];
        return patterns.some(pattern => pattern.test(cleanPhone));
    },
    
    // Validate email
    validateEmail: function(email) {
        const pattern = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
        return pattern.test(email);
    },
    
    // Format phone number
    formatPhoneNumber: function(phone) {
        const cleanPhone = phone.replace(/\D/g, '');
        if (cleanPhone.startsWith('0')) {
            return `+234${cleanPhone.slice(1)}`;
        } else if (cleanPhone.startsWith('234')) {
            return `+${cleanPhone}`;
        } else if (cleanPhone.length === 10) {
            return `+234${cleanPhone}`;
        }
        return phone;
    }
};

// UI Components
SwiftPay.ui = {
    // Show notification
    showNotification: function(message, type = 'info', duration = null) {
        const id = SwiftPay.utils.generateId();
        const alertClass = type === 'error' ? 'danger' : type;
        const iconClass = {
            success: 'fa-check-circle',
            error: 'fa-exclamation-circle',
            warning: 'fa-exclamation-triangle',
            info: 'fa-info-circle'
        }[type] || 'fa-info-circle';
        
        const notification = document.createElement('div');
        notification.id = `notification-${id}`;
        notification.className = `alert alert-${alertClass} alert-dismissible fade show notification`;
        notification.innerHTML = `
            <i class="fas ${iconClass} me-2"></i>
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(notification);
        
        // Auto-dismiss
        const timeoutDuration = duration || SwiftPay.config.notificationDuration;
        setTimeout(() => {
            const element = document.getElementById(`notification-${id}`);
            if (element) {
                const bsAlert = new bootstrap.Alert(element);
                bsAlert.close();
            }
        }, timeoutDuration);
    },
    
    // Show loading overlay
    showLoading: function(target) {
        const targetEl = typeof target === 'string' ? document.querySelector(target) : target;
        if (!targetEl) return;
        
        const overlay = document.createElement('div');
        overlay.className = 'loading-overlay';
        overlay.innerHTML = '<div class="loading-spinner"></div>';
        
        targetEl.style.position = 'relative';
        targetEl.appendChild(overlay);
        
        return () => {
            if (overlay.parentNode) {
                overlay.parentNode.removeChild(overlay);
            }
        };
    },
    
    // Hide loading overlay
    hideLoading: function(target) {
        const targetEl = typeof target === 'string' ? document.querySelector(target) : target;
        if (!targetEl) return;
        
        const overlay = targetEl.querySelector('.loading-overlay');
        if (overlay) {
            overlay.remove();
        }
    },
    
    // Show confirmation dialog
    showConfirm: function(message, title = 'Confirm Action') {
        return new Promise((resolve) => {
            const confirmed = confirm(`${title}\n\n${message}`);
            resolve(confirmed);
        });
    },
    
    // Animate number counting
    animateCounter: function(element, start, end, duration = 1000) {
        const range = end - start;
        const startTime = performance.now();
        
        function updateCounter(currentTime) {
            const elapsed = currentTime - startTime;
            const progress = Math.min(elapsed / duration, 1);
            
            const current = start + (range * progress);
            element.textContent = Math.floor(current).toLocaleString();
            
            if (progress < 1) {
                requestAnimationFrame(updateCounter);
            }
        }
        
        requestAnimationFrame(updateCounter);
    },
    
    // Update element with fade effect
    updateWithFade: function(element, newContent, duration = 300) {
        element.style.transition = `opacity ${duration}ms`;
        element.style.opacity = '0';
        
        setTimeout(() => {
            element.innerHTML = newContent;
            element.style.opacity = '1';
        }, duration / 2);
    }
};

// API Handling
SwiftPay.api = {
    // Make API request
    request: async function(url, options = {}) {
        const defaultOptions = {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': SwiftPay.config.csrfToken
            }
        };
        
        const finalOptions = { ...defaultOptions, ...options };
        
        // Add request to pending set
        const requestId = SwiftPay.utils.generateId();
        SwiftPay.state.pendingRequests.add(requestId);
        
        try {
            const response = await fetch(url, finalOptions);
            
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            
            const data = await response.json();
            return data;
        } catch (error) {
            console.error('API request failed:', error);
            throw error;
        } finally {
            SwiftPay.state.pendingRequests.delete(requestId);
        }
    },
    
    // Verify account number
    verifyAccount: async function(accountNumber) {
        try {
            const response = await this.request('/user/verify_account', {
                method: 'POST',
                body: JSON.stringify({ account_number: accountNumber })
            });
            return response;
        } catch (error) {
            SwiftPay.ui.showNotification('Failed to verify account number', 'error');
            return { success: false, message: 'Verification failed' };
        }
    },
    
    // Resend OTP
    resendOTP: async function() {
        try {
            const response = await this.request('/user/resend_otp', {
                method: 'POST'
            });
            
            if (response.success) {
                SwiftPay.ui.showNotification('OTP resent successfully', 'success');
            } else {
                SwiftPay.ui.showNotification(response.message || 'Failed to resend OTP', 'error');
            }
            
            return response;
        } catch (error) {
            SwiftPay.ui.showNotification('Failed to resend OTP', 'error');
            return { success: false };
        }
    }
};

// Real-time Features
SwiftPay.realtime = {
    // Start real-time updates
    start: function() {
        this.updateInterval = setInterval(() => {
            this.checkForUpdates();
        }, SwiftPay.config.autoRefreshInterval);
        
        console.log('Real-time updates started');
    },
    
    // Stop real-time updates
    stop: function() {
        if (this.updateInterval) {
            clearInterval(this.updateInterval);
            this.updateInterval = null;
        }
        console.log('Real-time updates stopped');
    },
    
    // Check for updates
    checkForUpdates: function() {
        // Only update if there are no pending requests
        if (SwiftPay.state.pendingRequests.size === 0) {
            this.updateDashboardMetrics();
            this.updateTransactionStatus();
        }
    },
    
    // Update dashboard metrics
    updateDashboardMetrics: function() {
        const balanceElements = document.querySelectorAll('[data-balance]');
        const pendingElements = document.querySelectorAll('[data-pending-count]');
        
        if (balanceElements.length > 0 || pendingElements.length > 0) {
            // In production, this would fetch real data
            // For now, we'll just add a subtle visual indicator
            document.querySelectorAll('.card').forEach(card => {
                card.classList.add('updating');
                setTimeout(() => card.classList.remove('updating'), 2000);
            });
        }
    },
    
    // Update transaction status
    updateTransactionStatus: function() {
        const pendingTransactions = document.querySelectorAll('.badge.bg-warning');
        if (pendingTransactions.length > 0) {
            // Simulate status updates
            console.log('Checking transaction status updates...');
        }
    }
};

// Security Features
SwiftPay.security = {
    // Setup security measures
    setup: function() {
        this.setupCSRFProtection();
        this.setupSessionTimeout();
        this.setupActivityTracking();
    },
    
    // CSRF Protection
    setupCSRFProtection: function() {
        // Add CSRF token to all AJAX requests
        const originalFetch = window.fetch;
        window.fetch = function(url, options = {}) {
            if (options.method && options.method.toUpperCase() !== 'GET') {
                options.headers = options.headers || {};
                options.headers['X-CSRF-Token'] = SwiftPay.config.csrfToken;
            }
            return originalFetch(url, options);
        };
    },
    
    // Session timeout handling
    setupSessionTimeout: function() {
        let activityTimer;
        const timeoutDuration = 30 * 60 * 1000; // 30 minutes
        
        const resetTimer = () => {
            clearTimeout(activityTimer);
            activityTimer = setTimeout(() => {
                SwiftPay.ui.showNotification('Your session will expire soon. Please save your work.', 'warning');
                
                setTimeout(() => {
                    window.location.href = '/auth/logout';
                }, 5 * 60 * 1000); // 5 minute warning
            }, timeoutDuration);
        };
        
        // Track user activity
        ['mousedown', 'mousemove', 'keypress', 'scroll', 'touchstart'].forEach(event => {
            document.addEventListener(event, resetTimer, true);
        });
        
        resetTimer();
    },
    
    // Activity tracking
    setupActivityTracking: function() {
        // Track page visibility
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                SwiftPay.realtime.stop();
            } else {
                SwiftPay.realtime.start();
            }
        });
        
        // Track online/offline status
        window.addEventListener('online', () => {
            SwiftPay.state.isOnline = true;
            SwiftPay.ui.showNotification('Connection restored', 'success');
            SwiftPay.realtime.start();
        });
        
        window.addEventListener('offline', () => {
            SwiftPay.state.isOnline = false;
            SwiftPay.ui.showNotification('You are offline. Some features may not work.', 'warning');
            SwiftPay.realtime.stop();
        });
    }
};

// Form Validation Enhancement
SwiftPay.validation = {
    // Setup form validation
    setupFormValidation: function() {
        document.querySelectorAll('.needs-validation').forEach(form => {
            form.addEventListener('submit', function(event) {
                if (!form.checkValidity()) {
                    event.preventDefault();
                    event.stopPropagation();
                    
                    // Focus on first invalid field
                    const firstInvalid = form.querySelector(':invalid');
                    if (firstInvalid) {
                        firstInvalid.focus();
                    }
                }
                form.classList.add('was-validated');
            }, false);
        });
    },
    
    // Real-time validation
    setupRealTimeValidation: function() {
        // Phone number validation
        document.querySelectorAll('input[type="tel"]').forEach(input => {
            input.addEventListener('input', function() {
                const isValid = SwiftPay.utils.validatePhoneNumber(this.value);
                this.setCustomValidity(isValid ? '' : 'Please enter a valid Nigerian phone number');
            });
        });
        
        // Email validation
        document.querySelectorAll('input[type="email"]').forEach(input => {
            input.addEventListener('blur', function() {
                const isValid = SwiftPay.utils.validateEmail(this.value);
                this.setCustomValidity(isValid ? '' : 'Please enter a valid email address');
            });
        });
        
        // Amount validation
        document.querySelectorAll('input[data-currency]').forEach(input => {
            input.addEventListener('input', function() {
                const value = parseFloat(this.value);
                const min = parseFloat(this.getAttribute('min')) || 0;
                const max = parseFloat(this.getAttribute('max')) || Infinity;
                
                if (isNaN(value) || value < min || value > max) {
                    this.setCustomValidity(`Please enter an amount between ${min} and ${max}`);
                } else {
                    this.setCustomValidity('');
                }
            });
        });
    }
};

// Mobile optimizations
SwiftPay.mobile = {
    // Setup mobile-specific features
    setup: function() {
        this.setupTouchGestures();
        this.setupViewportHandling();
        this.setupMobileNavigation();
    },
    
    // Touch gestures
    setupTouchGestures: function() {
        let touchStartX = 0;
        let touchStartY = 0;
        
        document.addEventListener('touchstart', function(e) {
            touchStartX = e.touches[0].clientX;
            touchStartY = e.touches[0].clientY;
        });
        
        document.addEventListener('touchend', function(e) {
            const touchEndX = e.changedTouches[0].clientX;
            const touchEndY = e.changedTouches[0].clientY;
            const deltaX = touchEndX - touchStartX;
            const deltaY = touchEndY - touchStartY;
            
            // Horizontal swipe detection
            if (Math.abs(deltaX) > Math.abs(deltaY) && Math.abs(deltaX) > 50) {
                if (deltaX > 0) {
                    // Swipe right
                    document.dispatchEvent(new CustomEvent('swipeRight'));
                } else {
                    // Swipe left
                    document.dispatchEvent(new CustomEvent('swipeLeft'));
                }
            }
        });
    },
    
    // Viewport handling
    setupViewportHandling: function() {
        // Handle virtual keyboard on mobile
        let viewportHeight = window.innerHeight;
        
        window.addEventListener('resize', () => {
            const currentHeight = window.innerHeight;
            const heightDifference = viewportHeight - currentHeight;
            
            if (heightDifference > 150) {
                // Virtual keyboard is likely open
                document.body.classList.add('keyboard-open');
            } else {
                document.body.classList.remove('keyboard-open');
            }
        });
    },
    
    // Mobile navigation
    setupMobileNavigation: function() {
        // Auto-collapse navbar on link click (mobile)
        document.querySelectorAll('.navbar-nav .nav-link').forEach(link => {
            link.addEventListener('click', () => {
                const navbar = document.querySelector('.navbar-collapse');
                if (navbar && navbar.classList.contains('show')) {
                    const bsCollapse = new bootstrap.Collapse(navbar);
                    bsCollapse.hide();
                }
            });
        });
    }
};

// Performance monitoring
SwiftPay.performance = {
    // Monitor performance
    monitor: function() {
        // Monitor page load time
        window.addEventListener('load', () => {
            const loadTime = performance.now();
            console.log(`Page loaded in ${loadTime.toFixed(2)}ms`);
            
            if (loadTime > 3000) {
                console.warn('Slow page load detected');
            }
        });
        
        // Monitor API response times
        const originalFetch = window.fetch;
        window.fetch = function(url, options = {}) {
            const startTime = performance.now();
            
            return originalFetch(url, options).then(response => {
                const endTime = performance.now();
                const duration = endTime - startTime;
                
                console.log(`API request to ${url} took ${duration.toFixed(2)}ms`);
                
                if (duration > 5000) {
                    console.warn(`Slow API response: ${url}`);
                }
                
                return response;
            });
        };
    }
};

// Initialize application when DOM is ready
document.addEventListener('DOMContentLoaded', function() {
    // Setup main application components
    SwiftPay.setupEventListeners = function() {
        // Global error handling
        window.addEventListener('error', function(e) {
            console.error('Global error:', e.error);
            SwiftPay.ui.showNotification('An unexpected error occurred', 'error');
        });
        
        // Unhandled promise rejection
        window.addEventListener('unhandledrejection', function(e) {
            console.error('Unhandled promise rejection:', e.reason);
            e.preventDefault();
        });
    };
    
    SwiftPay.initializeComponents = function() {
        SwiftPay.validation.setupFormValidation();
        SwiftPay.validation.setupRealTimeValidation();
        SwiftPay.mobile.setup();
        SwiftPay.performance.monitor();
    };
    
    SwiftPay.startRealTimeUpdates = function() {
        SwiftPay.realtime.start();
    };
    
    SwiftPay.setupSecurity = function() {
        SwiftPay.security.setup();
    };
    
    // Initialize the application
    SwiftPay.init();
});

// Export for global use
window.SwiftPay = SwiftPay;
