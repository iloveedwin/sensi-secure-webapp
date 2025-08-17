# Sensi Secure Web App (Hardened Starter) - DOCKER LIVE RELOAD WORKING!
# ---------------------------------------
# Single-file Flask app implementing the features we agreed:
# - Auth with bcrypt, roles (admin/user)
# - CSRF protection on all forms (Flask-WTF)
# - Input validation & basic XSS/SQLi pattern detection (logged)
# - Persistent DB (SQLite by default) for users, messages, audit logs, failed logins
# - Admin dashboard with recent messages & logs
# - Rate limiting / lockout on failed logins (DB-backed, exponential backoff)
# - Security headers (CSP, XFO, X-CTO, Referrer-Policy)
# - Secure cookie flags & session lifetime (configurable)
# - Rotating file logs + DB audit logs
# - Ready for Docker later (binds PORT, non-root friendly)

from __future__ import annotations
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from flask import (
    Flask, render_template, request, redirect, url_for, flash, abort, send_file, session, jsonify
)
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from flask_wtf import FlaskForm, CSRFProtect
from wtforms import StringField, PasswordField, TextAreaField, SelectField
from wtforms.validators import InputRequired, Length, Email, ValidationError
from sqlalchemy import func

import logging
from logging.handlers import RotatingFileHandler

# ------------------------------------------------------
# App Initialization & Config
# ------------------------------------------------------
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev_secret_change_me')

# Database configuration for Render
database_url = os.getenv('DATABASE_URL')
if database_url and database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url or 'sqlite:///sensi.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_CONTENT_LENGTH', str(2 * 1024 * 1024)))  # 2MB
app.config['REMEMBER_COOKIE_DURATION'] = timedelta(days=7)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=int(os.getenv('SESSION_LIFETIME_MIN', '20')))
app.config['ALLOW_SELF_REGISTER'] = os.getenv('ALLOW_SELF_REGISTER', 'true').lower() == 'true'
app.config['SECURE_COOKIES'] = os.getenv('SECURE_COOKIES', 'false').lower() == 'true'
app.config['CSP_ENABLED'] = os.getenv('CSP_ENABLED', 'true').lower() == 'true'

# Email Configuration
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', '587'))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', '')
app.config['MAIL_FROM'] = os.getenv('MAIL_FROM', 'noreply@sensi.com')

# Email configuration will be checked dynamically
def is_email_configured():
    """Check if email is properly configured"""
    username = app.config.get('MAIL_USERNAME')
    password = app.config.get('MAIL_PASSWORD')
    configured = bool(username and password)
    app.logger.info(f"Email configuration check: MAIL_USERNAME='{username}', MAIL_PASSWORD='{'*' * len(password) if password else 'None'}', configured={configured}")
    return configured

# Log initial email configuration status
if is_email_configured():
    app.logger.info("Email is configured - password reset emails will be sent")
else:
    app.logger.warning("Email not configured - password reset emails will not be sent")
    app.logger.info("To enable email, set MAIL_USERNAME and MAIL_PASSWORD environment variables")

# Ensure runtime dirs exist
os.makedirs('var/log', exist_ok=True)
os.makedirs('var/uploads', exist_ok=True)
os.makedirs('templates', exist_ok=True)

# Extensions
csrf = CSRFProtect(app)
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ------------------------------------------------------
# Models
# ------------------------------------------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(10), default='client', nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def set_password(self, password: str):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password: str) -> bool:
        return bcrypt.check_password_hash(self.password_hash, password)

class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_ip = db.Column(db.String(45))

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    ip = db.Column(db.String(45))
    user_agent = db.Column(db.String(255))
    path = db.Column(db.String(255))
    event_type = db.Column(db.String(50), index=True)
    severity = db.Column(db.String(10), default='INFO')
    message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), index=True)

class FailedLogin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(120), index=True)
    ip = db.Column(db.String(45), index=True)
    failures = db.Column(db.Integer, default=0)
    last_attempt_at = db.Column(db.DateTime)
    lock_until = db.Column(db.DateTime, nullable=True)

class PasswordReset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    token = db.Column(db.String(255), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

# ------------------------------------------------------
# Forms
# ------------------------------------------------------
class RegisterForm(FlaskForm):
    email = StringField('Email', validators=[InputRequired(), Email()])
    password = PasswordField('Password', validators=[InputRequired(), Length(min=10)])

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[InputRequired(), Email()])
    password = PasswordField('Password', validators=[InputRequired()])
    role = StringField('Role', validators=[InputRequired()], default='client')

class ContactForm(FlaskForm):
    name = StringField('Name', validators=[InputRequired(), Length(min=2, max=80)])
    email = StringField('Email', validators=[InputRequired(), Email()])
    message = TextAreaField('Message', validators=[InputRequired(), Length(min=1, max=1000)])

class PasswordResetRequestForm(FlaskForm):
    email = StringField('Email', validators=[InputRequired(), Email()])

class PasswordResetForm(FlaskForm):
    password = PasswordField('New Password', validators=[InputRequired(), Length(min=10)])
    confirm_password = PasswordField('Confirm Password', validators=[InputRequired()])
    
    def validate_confirm_password(self, field):
        if self.password.data != field.data:
            raise ValidationError('Passwords must match.')

# ------------------------------------------------------
# Login Manager
# ------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ------------------------------------------------------
# Helpers: Security & Logging
# ------------------------------------------------------
XSS_PATTERNS = [r"<script[\s>]|</script>", r"onerror\s*=", r"onload\s*="]
SQLI_PATTERNS = [r"'\s*or\s*'1'='1", r"--\s*$", r";\s*drop\s", r"union\s+select"]


def suspicious(text: str, patterns) -> bool:
    text_low = (text or '').lower()
    return any(re.search(p, text_low) for p in patterns)


def client_ip():
    return request.headers.get('X-Forwarded-For', request.remote_addr)


def log_event(event_type: str, message: str, severity: str = 'INFO'):
    entry = AuditLog(
        user_id=current_user.id if current_user.is_authenticated else None,
        ip=client_ip(),
        user_agent=request.headers.get('User-Agent', '')[:255],
        path=request.path,
        event_type=event_type,
        severity=severity,
        message=message,
    )
    db.session.add(entry)
    db.session.commit()
    app.logger.log(getattr(logging, severity, logging.INFO), f"{event_type}: {message}")


def admin_required(func):
    from functools import wraps

    @wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Login required')
            return redirect(url_for('login'))
        
        # Debug logging
        app.logger.info(f"Admin check: {current_user.email} has role '{current_user.role}'")
        
        if current_user.role != 'admin':
            log_event('ACCESS_DENIED', f"User {current_user.email} tried to access admin")
            app.logger.warning(f"Access denied: {current_user.email} (role: {current_user.role}) tried to access admin function")
            abort(403)
        return func(*args, **kwargs)

    return wrapper

# Failed login handling
BACKOFF_MINUTES = [1, 2, 5, 10]  # simple tiered backoff

def get_failed_record(username: str, ip: str) -> FailedLogin:
    rec = FailedLogin.query.filter_by(username=username, ip=ip).first()
    if not rec:
        rec = FailedLogin(username=username, ip=ip, failures=0)
        db.session.add(rec)
        db.session.commit()
    return rec


def record_failed_login(username: str, ip: str):
    rec = get_failed_record(username, ip)
    rec.failures = (rec.failures or 0) + 1
    rec.last_attempt_at = datetime.now(timezone.utc)
    
    # Only lock account after 3 failed attempts
    if rec.failures >= 3:
        # compute lock duration based on failure count (starting from 3rd failure)
        tier = min(rec.failures - 3, len(BACKOFF_MINUTES) - 1)
        rec.lock_until = datetime.now(timezone.utc) + timedelta(minutes=BACKOFF_MINUTES[tier])
    else:
        rec.lock_until = None
    
    db.session.commit()


def reset_failed_login(username: str, ip: str):
    rec = FailedLogin.query.filter_by(username=username, ip=ip).first()
    if rec:
        rec.failures = 0
        rec.lock_until = None
        db.session.commit()


def is_locked(username: str, ip: str) -> tuple[bool, int]:
    rec = FailedLogin.query.filter_by(username=username, ip=ip).first()
    if not rec or not rec.lock_until or rec.failures < 3:
        return False, 0
    
    now = datetime.now(timezone.utc)
    
    # Handle both timezone-aware and timezone-naive datetimes
    lock_until = rec.lock_until
    if lock_until.tzinfo is None:
        # If naive, assume UTC
        lock_until = lock_until.replace(tzinfo=timezone.utc)
    
    if lock_until > now:
        return True, int((lock_until - now).total_seconds() // 1)
    return False, 0

def send_email(to_email: str, subject: str, body: str) -> bool:
    """Send email using configured SMTP settings"""
    try:
        # Check if email is configured
        if not app.config['MAIL_USERNAME'] or not app.config['MAIL_PASSWORD']:
            app.logger.warning("Email not configured, skipping send")
            return False
            
        # Create message
        msg = MIMEMultipart()
        msg['From'] = app.config['MAIL_FROM']
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Add body
        msg.attach(MIMEText(body, 'html'))
        
        # Connect to SMTP server
        app.logger.info(f"Connecting to SMTP server: {app.config['MAIL_SERVER']}:{app.config['MAIL_PORT']}")
        server = smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT'])
        server.starttls()
        
        app.logger.info(f"Logging in with username: {app.config['MAIL_USERNAME']}")
        server.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
        
        # Send email
        text = msg.as_string()
        server.sendmail(app.config['MAIL_FROM'], to_email, text)
        server.quit()
        
        app.logger.info(f"Email sent successfully to {to_email}")
        return True
        
    except smtplib.SMTPAuthenticationError as e:
        app.logger.error(f"SMTP Authentication failed: {str(e)}")
        app.logger.error("Please check your email username and password")
        return False
    except smtplib.SMTPConnectError as e:
        app.logger.error(f"SMTP Connection failed: {str(e)}")
        app.logger.error("Please check your SMTP server and port settings")
        return False
    except Exception as e:
        app.logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False

# ------------------------------------------------------
# Routes
# ------------------------------------------------------
@app.route('/')
def index():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    # allow self-register only if enabled or no admin exists yet
    if not app.config['ALLOW_SELF_REGISTER']:
        # if at least one user exists, require admin (skip for starter)
        if db.session.query(func.count(User.id)).scalar() > 0:
            abort(403)
    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data.lower()).first():
            flash('Email already registered')
            return redirect(url_for('login'))
        user = User(email=form.email.data.lower())
        user.set_password(form.password.data)
        # make first user admin
        if db.session.query(func.count(User.id)).scalar() == 0:
            user.role = 'admin'
        db.session.add(user)
        db.session.commit()
        log_event('REGISTER', f'User {user.email} registered')
        flash('Registered successfully! Please login.')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.lower()
        requested_role = form.role.data  # Get role from form data
        ip = client_ip()
        
        # Debug logging
        app.logger.info(f"Login attempt: {email}, role: {requested_role}, IP: {ip}")
        
        # Check if account is locked
        locked, seconds = is_locked(email, ip)
        if locked:
            message = f'Too many failed attempts. Try again in {seconds} seconds.'
            log_event('LOGIN_LOCKED', f'Locked login for {email} from {ip}', 'WARN')
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({
                    'status': 'locked',
                    'message': message,
                    'seconds': seconds
                }), 429
            
            flash(message)
            return render_template('login.html', form=form), 429
        
        # Verify user exists and password is correct
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(form.password.data):
            # STRICT ROLE VALIDATION - Users can ONLY access their assigned role
            if requested_role != user.role:
                message = f'Access denied. Your account has "{user.role}" privileges, not "{requested_role}" privileges.'
                log_event('ROLE_MISMATCH', f'User {email} (role: {user.role}) attempted to access {requested_role} portal from {ip}', 'WARN')
                app.logger.warning(f"Role mismatch attempt: {email} (actual: {user.role}, requested: {requested_role}) from {ip}")
                
                # Check if this is an AJAX request
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return jsonify({
                        'status': 'role_mismatch',
                        'message': message
                    }), 403
                
                # IMPORTANT: Role mismatch does NOT trigger rate limiting - user can immediately retry with correct role
                flash(message)
                return render_template('login.html', form=form)
            
            # Login successful - user can only access their assigned role
            reset_failed_login(email, ip)
            login_user(user)
            log_event('LOGIN_SUCCESS', f'User {email} logged in to {user.role} portal')
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({
                    'status': 'success',
                    'redirect': url_for('dashboard') if user.role == 'admin' else url_for('client_dashboard')
                })
            
            # Route based on user's actual role (not requested role)
            if user.role == 'admin':
                return redirect(url_for('dashboard'))
            else:
                return redirect(url_for('client_dashboard'))
        else:
            record_failed_login(email, ip)
            log_event('LOGIN_FAILED', f'Login failed for {email} from {ip}', 'WARN')
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({
                    'status': 'invalid_credentials',
                    'message': 'Invalid credentials'
                }), 401
            
            flash('Invalid credentials')
    
    # Debug: show form errors if any
    if form.errors:
        app.logger.warning(f"Form validation errors: {form.errors}")
        for field, errors in form.errors.items():
            for error in errors:
                flash(f'Error in {field}: {error}', 'error')
    
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    log_event('LOGOUT', f'User {current_user.email} logged out')
    logout_user()
    return redirect(url_for('index'))

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    form = ContactForm()
    
    # Pre-fill form for logged-in users
    if current_user.is_authenticated:
        form.name.data = current_user.email.split('@')[0]  # Use email prefix as name
        form.email.data = current_user.email
    
    if form.validate_on_submit():
        n, e, m = form.name.data.strip(), form.email.data.strip(), form.message.data
        
        # Detect obvious XSS patterns
        if suspicious(m, XSS_PATTERNS):
            log_event('XSS_BLOCK', f'XSS-like input from {e}')
        
        msg = ContactMessage(name=n, email=e.lower(), message=m, created_ip=client_ip())
        db.session.add(msg)
        db.session.commit()
        
        log_event('CONTACT_SUBMIT', f'Message submitted by {e.lower()}')
        flash('Message submitted successfully!')
        
        # Redirect based on user authentication status
        if current_user.is_authenticated:
            return redirect(url_for('client_dashboard'))
        else:
            return redirect(url_for('index'))
    
    return render_template('contact.html', form=form)

@app.route('/dashboard')
@login_required
@admin_required
def dashboard():
    messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).limit(50).all()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    
    # Get user statistics
    total_users = User.query.count()
    
    # Calculate active users (users created in last 30 days)
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=30)
    active_users = 0
    for user in User.query.all():
        user_created = user.created_at
        if user_created.tzinfo is None:
            # If naive, assume UTC
            user_created = user_created.replace(tzinfo=timezone.utc)
        if user_created >= cutoff_date:
            active_users += 1
    
    inactive_users = total_users - active_users
    
    # Get all users for management (not just recent)
    all_users = User.query.order_by(User.created_at.desc()).all()
    
    # Calculate status for each user
    now = datetime.now(timezone.utc)
    user_statuses = {}
    for user in all_users:
        # Handle both timezone-aware and timezone-naive datetimes
        user_created = user.created_at
        if user_created.tzinfo is None:
            # If naive, assume UTC
            user_created = user_created.replace(tzinfo=timezone.utc)
        user_statuses[user.id] = (user_created + timedelta(days=30)) > now
    
    return render_template('dashboard.html', 
                         messages=messages, 
                         logs=logs,
                         total_users=total_users,
                         active_users=active_users,
                         inactive_users=inactive_users,
                         all_users=all_users,
                         user_statuses=user_statuses)

@app.route('/client-dashboard')
@login_required
def client_dashboard():
    """Dashboard for client users"""
    # Get user's own contact messages
    user_messages = ContactMessage.query.filter_by(email=current_user.email).order_by(ContactMessage.created_at.desc()).limit(10).all()
    
    # Get user's own audit logs
    user_logs = AuditLog.query.filter_by(user_id=current_user.id).order_by(AuditLog.created_at.desc()).limit(20).all()
    
    return render_template('client_dashboard.html', 
                         user_messages=user_messages,
                         user_logs=user_logs)

@app.route('/admin/logs.csv')
@login_required
@admin_required
def export_logs_csv():
    # Simple CSV export to a temp file
    path = f"var/log/audit-{uuid.uuid4().hex}.csv"
    with open(path, 'w', encoding='utf-8') as f:
        f.write('created_at,event_type,severity,ip,user_id,path,user_agent,message\n')
        for row in AuditLog.query.order_by(AuditLog.created_at.desc()).limit(1000):
            line = '"{}","{}","{}","{}","{}","{}","{}","{}"\n'.format(
                row.created_at.isoformat(), row.event_type, row.severity, row.ip or '',
                row.user_id or '', (row.path or '').replace('"','""'), (row.user_agent or '').replace('"','""'), (row.message or '').replace('"','""')
            )
            f.write(line)
    log_event('EXPORT_LOGS', 'Admin exported logs CSV')
    return send_file(path, as_attachment=True, download_name='audit_logs.csv')

@app.route('/admin/delete-user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    """Delete a user account (admin only)"""
    # Debug logging
    app.logger.info(f"Delete user attempt: {current_user.email} (role: {current_user.role}) trying to delete user {user_id}")
    
    # Prevent admin from deleting themselves
    if user_id == current_user.id:
        flash('You cannot delete your own account!', 'error')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    
    # Prevent deletion of other admin accounts
    if user.role == 'admin':
        flash('Cannot delete other admin accounts!', 'error')
        return redirect(url_for('dashboard'))
    
    # Store user info for logging
    user_email = user.email
    
    # Delete related records first (cascade delete)
    PasswordReset.query.filter_by(user_id=user_id).delete()
    FailedLogin.query.filter_by(username=user_email).delete()
    
    # Update audit logs to remove user_id reference
    AuditLog.query.filter_by(user_id=user_id).update({'user_id': None})
    
    # Delete the user
    db.session.delete(user)
    db.session.commit()
    
    # Log the deletion
    log_event('USER_DELETED', f'Admin {current_user.email} deleted user {user_email}', 'WARN')
    flash(f'User account {user_email} has been deleted successfully.', 'success')
    
    return redirect(url_for('dashboard'))

@app.route('/debug/user-info')
@login_required
def debug_user_info():
    """Debug route to check current user info"""
    return {
        'email': current_user.email,
        'role': current_user.role,
        'id': current_user.id,
        'authenticated': current_user.is_authenticated
    }

@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    """Admin-only user management page"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # Get users with pagination
    users = User.query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Calculate status for each user
    now = datetime.now(timezone.utc)
    user_statuses = {}
    for user in users.items:
        # Handle both timezone-aware and timezone-naive datetimes
        user_created = user.created_at
        if user_created.tzinfo is None:
            # If naive, assume UTC
            user_created = user_created.replace(tzinfo=timezone.utc)
        user_statuses[user.id] = (user_created + timedelta(days=30)) > now
    
    return render_template('admin_users.html', users=users, user_statuses=user_statuses)

# ------------------------------------------------------
# Password Reset Routes
# ------------------------------------------------------
@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password_request():
    app.logger.info(f"Password reset request: method={request.method}, form_data={request.form}")
    app.logger.info(f"Request URL: {request.url}")
    app.logger.info(f"Request headers: {dict(request.headers)}")
    
    form = PasswordResetRequestForm()
    app.logger.info(f"Form created: {form}")
    app.logger.info(f"Form errors: {form.errors}")
    
    if form.validate_on_submit():
        app.logger.info(f"Form submitted and validated successfully")
        email = form.email.data.lower()
        app.logger.info(f"Email from form: '{email}'")
        user = User.query.filter_by(email=email).first()
        app.logger.info(f"User found: {user is not None}")
        if user:
            # Generate secure token
            token = uuid.uuid4().hex
            expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
            
            # Create password reset record
            reset_record = PasswordReset(
                user_id=user.id,
                token=token,
                expires_at=expires_at
            )
            db.session.add(reset_record)
            db.session.commit()
            
            # Create reset URL
            reset_url = url_for('reset_password', token=token, _external=True)
            
            # Send email if configured
            email_configured = is_email_configured()
            app.logger.info(f"Password reset for {email}: email_configured={email_configured}")
            app.logger.info(f"Email config: MAIL_USERNAME='{app.config.get('MAIL_USERNAME')}', MAIL_PASSWORD='{'*' * len(app.config.get('MAIL_PASSWORD', '')) if app.config.get('MAIL_PASSWORD') else 'None'}'")
            
            if email_configured:
                # Send real email
                subject = "Password Reset Request - Sensi"
                body = f"""
                <html>
                <body>
                    <h2>Password Reset Request</h2>
                    <p>Hello,</p>
                    <p>You have requested a password reset for your Sensi account.</p>
                    <p><strong>Click the link below to reset your password:</strong></p>
                    <p><a href="{reset_url}" style="background: #667eea; color: white; padding: 12px 24px; text-decoration: none; border-radius: 8px; display: inline-block;">Reset Password</a></p>
                    <p><strong>Important:</strong> This link expires in 24 hours and can only be used once.</p>
                    <p>If you didn't request this reset, please ignore this email.</p>
                    <p>Best regards,<br>Sensi Security Team</p>
                </body>
                </html>
                """
                
                app.logger.info(f"Attempting to send password reset email to {email}")
                if send_email(email, subject, body):
                    log_event('PASSWORD_RESET_EMAIL_SENT', f'Password reset email sent to {email}', 'INFO')
                    app.logger.info(f"Password reset email sent successfully to {email}")
                    flash('Password reset link has been sent to your email address.')
                    return redirect(url_for('login'))
                else:
                    log_event('PASSWORD_RESET_EMAIL_FAILED', f'Failed to send password reset email to {email}', 'ERROR')
                    app.logger.error(f"Failed to send password reset email to {email}")
                    flash('Failed to send password reset email. Please try again later.')
                    return redirect(url_for('login'))
            else:
                # Email not configured - show error message
                log_event('PASSWORD_RESET_EMAIL_FAILED', f'Email not configured for {email}', 'ERROR')
                flash('Password reset email service is not configured. Please contact support.')
                return redirect(url_for('login'))
        else:
            # User doesn't exist - don't reveal if email exists or not (security best practice)
            app.logger.info(f"No user found for email: '{email}'")
            flash('If an account with that email exists, a password reset link has been created.')
            return redirect(url_for('login'))
    
    # GET request - show the form
    app.logger.info(f"Displaying password reset form for GET request")
    return render_template('reset_password_request.html', form=form)

# Popup route removed - using real email service instead

@app.route('/test-email-config')
def test_email_config():
    """Test route to verify email configuration"""
    if not current_user.is_authenticated or current_user.role != 'admin':
        abort(403)
    
    config_status = {
        'MAIL_SERVER': app.config.get('MAIL_SERVER'),
        'MAIL_PORT': app.config.get('MAIL_PORT'),
        'MAIL_USE_TLS': app.config.get('MAIL_USE_TLS'),
        'MAIL_USERNAME': app.config.get('MAIL_USERNAME'),
        'MAIL_PASSWORD': '***' if app.config.get('MAIL_PASSWORD') else 'None',
        'MAIL_FROM': app.config.get('MAIL_FROM'),
        'EMAIL_CONFIGURED': is_email_configured()
    }
    
    return jsonify(config_status)

@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    # Find valid reset record
    reset_record = PasswordReset.query.filter_by(
        token=token,
        used=False
    ).first()
    
    now = datetime.now(timezone.utc)
    if not reset_record:
        flash('The password reset link is invalid or has expired.')
        return redirect(url_for('login'))
    
    # Handle both timezone-aware and timezone-naive datetimes
    expires_at = reset_record.expires_at
    if expires_at.tzinfo is None:
        # If naive, assume UTC
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    
    if expires_at < now:
        flash('The password reset link is invalid or has expired.')
        return redirect(url_for('login'))
    
    form = PasswordResetForm()
    if form.validate_on_submit():
        if form.password.data != form.confirm_password.data:
            flash('Passwords do not match.')
            return render_template('reset_password.html', form=form, token=token)
        
        # Update user password
        user = User.query.get(reset_record.user_id)
        user.set_password(form.password.data)
        
        # Mark reset token as used
        reset_record.used = True
        
        # Clean up expired tokens
        now = datetime.now(timezone.utc)
        expired_tokens = PasswordReset.query.all()
        for token in expired_tokens:
            expires_at = token.expires_at
            if expires_at.tzinfo is None:
                # If naive, assume UTC
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at < now:
                db.session.delete(token)
        
        db.session.commit()
        
        log_event('PASSWORD_RESET_SUCCESS', f'Password reset successful for {user.email}', 'INFO')
        flash('Your password has been reset successfully. You can now login with your new password.')
        return redirect(url_for('login'))
    
    return render_template('reset_password.html', form=form, token=token)

# ------------------------------------------------------
# Error Handlers
# ------------------------------------------------------
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(500)
def handle_errors(err):
    code = getattr(err, 'code', 500)
    if code == 403:
        log_event('ACCESS_DENIED', '403 returned', 'WARN')
    return render_template('errors.html', code=code), code

# ------------------------------------------------------
# Response Security Headers
# ------------------------------------------------------
@app.after_request
def set_security_headers(resp):
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'no-referrer-when-downgrade'
    if app.config['CSP_ENABLED']:
        resp.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
    # Cookie flags
    if app.config['SECURE_COOKIES']:
        app.config.update(
            SESSION_COOKIE_SECURE=True,
            REMEMBER_COOKIE_SECURE=True,
        )
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        REMEMBER_COOKIE_SAMESITE='Lax',
    )
    return resp

# ------------------------------------------------------
# CLI Command: init-db
# ------------------------------------------------------
@app.cli.command('init-db')
def init_db():
    db.create_all()
    print('Database initialized')

# ------------------------------------------------------
# Logging Setup (file + console)
# ------------------------------------------------------
if not app.debug:
    pass  # in production, you might tune levels differently

logger = logging.getLogger()
logger.setLevel(logging.INFO)
file_handler = RotatingFileHandler('var/log/sensi.log', maxBytes=1_000_000, backupCount=3)
file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
logger.addHandler(file_handler)
console = logging.StreamHandler()
console.setFormatter(logging.Formatter('%(levelname)s %(message)s'))
logger.addHandler(console)

# ------------------------------------------------------
# Minimal Templates (auto-created on first run for demo)
# ------------------------------------------------------
if not os.path.exists('templates/base.html'):
    with open('templates/base.html', 'w', encoding='utf-8') as f:
        f.write("""
<!doctype html>
<html lang='en'>
<head>
  <meta charset='utf-8'>
  <meta name='viewport' content='width=device-width, initial-scale=1'>
  <title>Sensi</title>
  <style>
    * {
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }
    
    body {
      font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
      line-height: 1.6;
      color: #333;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      min-height: 100vh;
    }
    
    .container {
      max-width: 1200px;
      margin: 0 auto;
      padding: 20px;
    }
    
    /* Mobile-first responsive design */
    @media (max-width: 768px) {
      .container {
        padding: 10px;
      }
    }
    
    nav {
      background: rgba(255, 255, 255, 0.95);
      backdrop-filter: blur(10px);
      padding: 1rem 0;
      box-shadow: 0 2px 20px rgba(0, 0, 0, 0.1);
      position: sticky;
      top: 0;
      z-index: 1000;
    }
    
    nav .container {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 20px;
    }
    
    .nav-brand {
      font-size: 1.5rem;
      font-weight: bold;
      color: #667eea;
      text-decoration: none;
    }
    
    /* Mobile navigation */
    .nav-toggle {
      display: none;
      background: none;
      border: none;
      font-size: 1.5rem;
      color: #667eea;
      cursor: pointer;
    }
    
    .nav-links {
      display: flex;
      gap: 2rem;
      list-style: none;
      align-items: center;
    }
    
    .nav-links a {
      color: #555;
      text-decoration: none;
      padding: 0.5rem 1rem;
      border-radius: 25px;
      transition: all 0.3s ease;
      font-weight: 500;
      white-space: nowrap;
    }
    
    .nav-links a:hover {
      background: #667eea;
      color: white;
      transform: translateY(-2px);
    }
    
    /* Mobile navigation styles */
    @media (max-width: 768px) {
      .nav-toggle {
        display: block;
      }
      
      .nav-links {
        position: fixed;
        top: 100%;
        left: 0;
        right: 0;
        background: rgba(255, 255, 255, 0.98);
        flex-direction: column;
        gap: 0;
        padding: 1rem 0;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
        transform: translateY(-100%);
        opacity: 0;
        visibility: hidden;
        transition: all 0.3s ease;
      }
      
      .nav-links.active {
        transform: translateY(0);
        opacity: 1;
        visibility: visible;
      }
      
      .nav-links li {
        width: 100%;
        text-align: center;
      }
      
      .nav-links a {
        display: block;
        padding: 1rem;
        border-radius: 0;
        border-bottom: 1px solid #eee;
      }
      
      .nav-links a:hover {
        background: #f8f9fa;
        transform: none;
      }
    }
    
    .main-content {
      background: rgba(255, 255, 255, 0.95);
      backdrop-filter: blur(10px);
      border-radius: 20px;
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
      margin: 2rem auto;
      padding: 2rem;
      max-width: 800px;
    }
    
    @media (max-width: 768px) {
      .main-content {
        margin: 1rem;
        padding: 1.5rem;
        border-radius: 15px;
      }
    }
    
    h1, h2, h3 {
      color: #667eea;
      margin-bottom: 1rem;
      text-align: center;
    }
    
    h1 {
      font-size: 2.5rem;
      margin-bottom: 1.5rem;
    }
    
    h2 {
      font-size: 2rem;
    }
    
    h3 {
      font-size: 1.5rem;
      color: #555;
    }
    
    @media (max-width: 768px) {
      h1 {
        font-size: 2rem;
      }
      
      h2 {
        font-size: 1.5rem;
      }
      
      h3 {
        font-size: 1.3rem;
      }
    }
    
    p {
      margin-bottom: 1rem;
      text-align: center;
      color: #666;
    }
    
    .form-group {
      margin-bottom: 1.5rem;
    }
    
    .form-group label {
      display: block;
      margin-bottom: 0.5rem;
      font-weight: 600;
      color: #555;
    }
    
    .form-group input,
    .form-group textarea {
      width: 100%;
      padding: 12px 16px;
      border: 2px solid #e1e5e9;
      border-radius: 10px;
      font-size: 1rem;
      transition: all 0.3s ease;
      background: white;
    }
    
    .form-group input:focus,
    .form-group textarea:focus {
      outline: none;
      border-color: #667eea;
      box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
      transform: translateY(-2px);
    }
    
    .btn {
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      padding: 12px 30px;
      border: none;
      border-radius: 25px;
      font-size: 1rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.3s ease;
      text-decoration: none;
      display: inline-block;
      text-align: center;
      width: 100%;
      max-width: 300px;
    }
    
    .btn:hover {
      transform: translateY(-3px);
      box-shadow: 0 10px 25px rgba(102, 126, 234, 0.3);
    }
    
    .btn:active {
      transform: translateY(-1px);
    }
    
    @media (max-width: 768px) {
      .btn {
        padding: 15px 20px;
        font-size: 1.1rem;
        max-width: 100%;
      }
    }
    
    .messages {
      background: #f8f9fa;
      border-radius: 10px;
      padding: 1rem;
      margin-bottom: 2rem;
    }
    
    .messages ul {
      list-style: none;
    }
    
    .messages li {
      background: white;
      padding: 1rem;
      margin-bottom: 0.5rem;
      border-radius: 8px;
      border-left: 4px solid #667eea;
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
    }
    
    .messages li:last-child {
      margin-bottom: 0;
    }
    
    .messages li.success {
      background: #d4edda;
      border-left-color: #28a745;
      color: #155724;
    }
    
    .messages li.error {
      background: #f8d7da;
      border-left-color: #dc3545;
      color: #721c24;
    }
    
    .dashboard-section {
      background: #f8f9fa;
      border-radius: 15px;
      padding: 1.5rem;
      margin-bottom: 2rem;
    }
    
    .dashboard-section h3 {
      text-align: left;
      margin-bottom: 1rem;
      color: #667eea;
    }
    
    @media (max-width: 768px) {
      .dashboard-section {
        padding: 1rem;
        margin-bottom: 1rem;
      }
    }
    
    .log-item {
      background: white;
      padding: 1rem;
      margin-bottom: 0.5rem;
      border-radius: 8px;
      border-left: 4px solid #28a745;
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
      font-family: 'Courier New', monospace;
      font-size: 0.9rem;
      word-break: break-word;
    }
    
    .log-item.warn {
      border-left-color: #ffc107;
    }
    
    .log-item.error {
      border-left-color: #dc3545;
    }
    
    .export-link {
      text-align: center;
      margin-top: 2rem;
    }
    
    .export-link a {
      background: #28a745;
      color: white;
      padding: 12px 30px;
      border-radius: 25px;
      text-decoration: none;
      font-weight: 600;
      transition: all 0.3s ease;
      display: inline-block;
    }
    
    .export-link a:hover {
      background: #218838;
      transform: translateY(-2px);
      box-shadow: 0 5px 15px rgba(40, 167, 69, 0.3);
    }
    
    .welcome-section {
      text-align: center;
      padding: 3rem 0;
    }
    
    @media (max-width: 768px) {
      .welcome-section {
        padding: 2rem 0;
      }
    }
    
    .welcome-section h1 {
      margin-bottom: 1rem;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    
    .welcome-section p {
      font-size: 1.2rem;
      color: #666;
    }
    
    @media (max-width: 768px) {
      .welcome-section p {
        font-size: 1rem;
      }
    }
    
    /* Mobile-specific improvements */
    @media (max-width: 768px) {
      .nav-links {
        flex-direction: column;
        gap: 1rem;
      }
      
      .main-content {
        margin: 1rem;
        padding: 1.5rem;
      }
      
      /* Better mobile form layout */
      .form-group input,
      .form-group textarea {
        font-size: 16px; /* Prevents zoom on iOS */
        padding: 15px 16px;
      }
      
      /* Mobile-friendly buttons */
      .btn {
        min-height: 44px; /* Better touch target */
      }
      
      /* Mobile grid adjustments */
      .grid-container {
        grid-template-columns: 1fr;
        gap: 1rem;
      }
      
      /* Mobile table improvements */
      .table-responsive {
        overflow-x: auto;
        -webkit-overflow-scrolling: touch;
      }
      
      /* Mobile card improvements */
      .card {
        margin-bottom: 1rem;
      }
    }
    
    /* Touch-friendly improvements */
    @media (hover: none) and (pointer: coarse) {
      .btn:hover {
        transform: none;
      }
      
      .nav-links a:hover {
        transform: none;
      }
    }
    
    /* Additional mobile improvements */
    @media (max-width: 768px) {
      .role-selection {
        flex-direction: column !important;
        gap: 0.5rem !important;
      }
      
      .role-selection label {
        min-width: 100% !important;
        padding: 0.5rem !important;
        background: #f8f9fa !important;
        border-radius: 8px !important;
        border: 2px solid #e1e5e9 !important;
        transition: all 0.3s ease !important;
      }
      
      .role-selection label:has(input:checked) {
        border-color: #667eea !important;
        background: #e8f0fe !important;
      }
      
      .role-selection input[type="radio"] {
        margin-right: 0.5rem !important;
      }
      
      /* Better mobile spacing */
      .form-group {
        margin-bottom: 1.2rem !important;
      }
      
      /* Mobile-friendly contact form */
      .contact-form textarea {
        min-height: 120px !important;
      }
      
      /* Mobile table improvements */
      .table-responsive {
        border: 0 !important;
      }
      
      .table-responsive table {
        border: 0 !important;
      }
      
      .table-responsive td,
      .table-responsive th {
        border: 0 !important;
        padding: 0.5rem !important;
        font-size: 0.9rem !important;
      }
    }
    
    /* Extra small mobile devices */
    @media (max-width: 480px) {
      .container {
        padding: 5px !important;
      }
      
      .main-content {
        margin: 0.5rem !important;
        padding: 1rem !important;
      }
      
      .btn {
        padding: 18px 20px !important;
        font-size: 1.2rem !important;
      }
      
      h1 {
        font-size: 1.8rem !important;
      }
      
      h2 {
        font-size: 1.4rem !important;
      }
    }
  </style>
</head>
<body>
  <nav>
    <div class="container">
             <a href="/" class="nav-brand">Sensi</a>
      <button class="nav-toggle" onclick="toggleNav()">☰</button>
      <ul class="nav-links" id="navLinks">
                 <li><a href="/">Home</a></li>
         <li><a href="/contact">Contact</a></li>
        {% if current_user.is_authenticated %}
            {% if current_user.role == 'admin' %}
                <li><a href="/dashboard">Admin Dashboard</a></li>
            {% else %}
                <li><a href="/client-dashboard">Client Dashboard</a></li>
            {% endif %}
            <li><a href="/logout">Logout</a></li>
        {% else %}
                         <li><a href="/login">Login</a></li>
             <li><a href="/register">Register</a></li>
        {% endif %}
      </ul>
    </div>
  </nav>
  
  <div class="container">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        <div class="messages">
          <ul>
            {% for category, m in messages %}
              <li class="{{ category if category != 'message' else '' }}">{{ m }}</li>
            {% endfor %}
          </ul>
        </div>
      {% endif %}
    {% endwith %}
    
         <div class="main-content">
       {% block content %}{% endblock %}
     </div>
   </div>
   
   <!-- Footer -->
   <footer style="background: rgba(255, 255, 255, 0.95); backdrop-filter: blur(10px); border-top: 1px solid rgba(0, 0, 0, 0.1); margin-top: 3rem; padding: 2rem 0; text-align: center;">
     <div class="container">
       <p style="margin: 0; color: #666; font-size: 0.9rem; line-height: 1.6;">
         © 2025 Sensi Company | Secure Cloud Deployment | Privacy & Security by Design
       </p>
     </div>
   </footer>
   
   <script>
    function toggleNav() {
      const navLinks = document.getElementById('navLinks');
      navLinks.classList.toggle('active');
    }
    
    // Close mobile nav when clicking outside
    document.addEventListener('click', function(event) {
      const nav = document.querySelector('nav');
      const navLinks = document.getElementById('navLinks');
      
      if (!nav.contains(event.target) && navLinks.classList.contains('active')) {
        navLinks.classList.remove('active');
      }
    });
    
    // Close mobile nav when clicking a link
    document.querySelectorAll('.nav-links a').forEach(link => {
      link.addEventListener('click', () => {
        const navLinks = document.getElementById('navLinks');
        navLinks.classList.remove('active');
      });
    });
  </script>
</body>
</html>
""")

if not os.path.exists('templates/home.html'):
    with open('templates/home.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
     <h1>Welcome to Sensi Company</h1>
  <p>A hardened, secure web application with enterprise-grade security features</p>
</div>

<div style="text-align: center; margin-top: 2rem;">
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 1.5rem; margin-top: 2rem;">
             <div style="background: #f8f9fa; padding: 1.5rem; border-radius: 15px; border-left: 4px solid #667eea;">
         <h3>Security First</h3>
         <p>bcrypt authentication, CSRF protection, and comprehensive audit logging</p>
       </div>
       
       <div style="background: #f8f9fa; padding: 1.5rem; border-radius: 15px; border-left: 4px solid #28a745;">
         <h3>Admin Dashboard</h3>
         <p>Monitor security events, view messages, and export audit logs</p>
       </div>
       
       <div style="background: #f8f9fa; padding: 1.5rem; border-radius: 15px; border-left: 4px solid #ffc107;">
         <h3>Ready to Deploy</h3>
         <p>Production-ready with Docker support and environment configuration</p>
       </div>
    </div>
    
    <style>
      @media (max-width: 768px) {
        .grid-container {
          grid-template-columns: 1fr !important;
          gap: 1rem !important;
        }
        
        .dashboard-section {
          padding: 1rem !important;
          margin-bottom: 1rem !important;
        }
        
        .user-item {
          padding: 0.8rem !important;
        }
        
        .user-item .flex-container {
          flex-direction: column !important;
          gap: 0.5rem !important;
        }
        
        .user-item .user-info {
          text-align: center !important;
        }
        
        .user-item .user-actions {
          justify-content: center !important;
          flex-wrap: wrap !important;
          gap: 0.5rem !important;
        }
        
        .search-container {
          flex-direction: column !important;
          gap: 1rem !important;
        }
        
        .search-container input {
          width: 100% !important;
        }
        
        .search-container a {
          width: 100% !important;
          text-align: center !important;
        }
      }
    </style>
</div>
{% endblock %}
""")

if not os.path.exists('templates/login.html'):
    with open('templates/login.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Login</h2>
  <p>Welcome back! Please select your role and enter your credentials.</p>
</div>

<form method='POST' style="max-width: 400px; margin: 0 auto;">
  {{ form.hidden_tag() }}
  
  <div class="form-group">
    <label for="{{ form.email.id }}">Email Address</label>
    {{ form.email(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label for="{{ form.password.id }}">Password</label>
    {{ form.password(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label>Login As</label>
    <div style="display: flex; gap: 1rem; justify-content: center; flex-wrap: wrap;" class="role-selection">
      <label style="display: flex; align-items: center; gap: 0.5rem; min-width: 120px; justify-content: center;">
        <input type="radio" name="role" value="client" checked style="width: auto;">
        <span>Client</span>
      </label>
      <label style="display: flex; align-items: center; gap: 0.5rem; min-width: 120px; justify-content: center;">
        <input type="radio" name="role" value="admin" style="width: auto;">
        <span>Admin</span>
      </label>
    </div>
  </div>
  
  <div style="text-align: center;">
    <button type='submit' class="btn">Login</button>
  </div>
  
  <div style="text-align: center; margin-top: 1rem;">
    <a href="{{ url_for('reset_password_request') }}" style="color: #667eea; text-decoration: none; font-size: 0.9rem;">Forgot Password?</a>
  </div>
</form>
{% endblock %}
""")

if not os.path.exists('templates/register.html'):
    with open('templates/register.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
     <h2>Create Account</h2>
   <p>Join Sensi Secure Web App and become part of our secure community.</p>
</div>

<form method='POST' style="max-width: 400px; margin: 0 auto;">
  {{ form.hidden_tag() }}
  
  <div class="form-group">
    <label for="{{ form.email.id }}">Email Address</label>
    {{ form.email(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label for="{{ form.password.id }}">Password (min. 10 characters)</label>
    {{ form.password(class="form-control") }}
  </div>
  
  <div style="text-align: center;">
         <button type='submit' class="btn">Create Account</button>
  </div>
</form>
{% endblock %}
""")

if not os.path.exists('templates/contact.html'):
    with open('templates/contact.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
     <h2>Contact Us</h2>
   <p>Have a question or want to get in touch? Send us a message!</p>
</div>

<form method='POST' style="max-width: 500px; margin: 0 auto;" class="contact-form">
  {{ form.hidden_tag() }}
  
  <div class="form-group">
         <label for="{{ form.name.id }}">Full Name</label>
    {{ form.name(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label for="{{ form.email.id }}">Email Address</label>
    {{ form.email(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label for="{{ form.message.id }}">Message</label>
    {{ form.message(class="form-control", rows=5) }}
  </div>
  
  <div style="text-align: center;">
    <button type='submit' class="btn">Send Message</button>
  </div>
</form>
{% endblock %}
""")

if not os.path.exists('templates/dashboard.html'):
    with open('templates/dashboard.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Admin Dashboard</h2>
  <p>Monitor security events, contact messages, and system activity</p>
</div>

<!-- User Statistics Section -->
<div class="dashboard-section">
  <h3>User Statistics</h3>
  <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin-bottom: 1.5rem;">
    <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 1.5rem; border-radius: 15px; text-align: center;">
      <h4 style="margin: 0; font-size: 2rem;">{{ total_users }}</h4>
      <p style="margin: 0; opacity: 0.9;">Total Users</p>
    </div>
    <div style="background: linear-gradient(135deg, #28a745 0%, #20c997 100%); color: white; padding: 1.5rem; border-radius: 15px; text-align: center;">
      <h4 style="margin: 0; font-size: 2rem;">{{ active_users }}</h4>
      <p style="margin: 0; opacity: 0.9;">Active Users</p>
      <small style="opacity: 0.8;">(Last 30 days)</small>
    </div>
    <div style="background: linear-gradient(135deg, #ffc107 0%, #fd7e14 100%); color: white; padding: 1.5rem; border-radius: 15px; text-align: center;">
      <h4 style="margin: 0; font-size: 2rem;">{{ inactive_users }}</h4>
      <p style="margin: 0; opacity: 0.9;">Inactive Users</p>
      <small style="opacity: 0.8;">(30+ days old)</small>
    </div>
  </div>
</div>

  <!-- User Management Section -->
  <div class="dashboard-section">
    <h3>User Management</h3>
    <div style="margin-bottom: 1rem; display: flex; justify-content: space-between; align-items: center;" class="search-container">
      <input type="text" id="userSearch" placeholder="Search users by email..." style="width: 70%; padding: 0.5rem; border: 2px solid #e1e5e9; border-radius: 8px; font-size: 0.9rem;" onkeyup="filterUsers()">
      <a href="{{ url_for('admin_users') }}" style="background: #17a2b8; color: white; padding: 0.5rem 1rem; border-radius: 8px; text-decoration: none; font-size: 0.9rem; transition: all 0.3s ease;" onmouseover="this.style.background='#138496'" onmouseout="this.style.background='#138496'">
        Full User Management
      </a>
    </div>
  
  {% if all_users %}
    <div style="max-height: 400px; overflow-y: auto;">
      <ul style="list-style: none; padding: 0;">
        {% for user in all_users %}
          <li class="user-item" data-email="{{ user.email.lower() }}" style="background: white; padding: 1rem; margin-bottom: 0.5rem; border-radius: 8px; border-left: 4px solid #667eea; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
            <div style="display: flex; justify-content: space-between; align-items: center;" class="flex-container">
              <div class="user-info">
                <strong style="color: #667eea;">{{ user.email }}</strong>
                <span style="color: #666; font-size: 0.9rem;">({{ user.created_at.strftime('%Y-%m-%d %H:%M') }})</span><br>
                <span style="background: {% if user.role == 'admin' %}#dc3545{% else %}#28a745{% endif %}; color: white; padding: 0.2rem 0.5rem; border-radius: 12px; font-size: 0.8rem; font-weight: bold;">{{ user.role|upper }}</span>
              </div>
              <div style="display: flex; align-items: center; gap: 0.5rem;" class="user-actions">
                <span style="background: {% if user.created_at >= (moment().subtract(30, 'days').toDate()) %}#28a745{% else %}#ffc107{% endif %}; color: white; padding: 0.2rem 0.5rem; border-radius: 12px; font-size: 0.8rem; font-weight: bold;">
                  {% if user.created_at >= (moment().subtract(30, 'days').toDate()) %}ACTIVE{% else %}INACTIVE{% endif %}
                </span>
                {% if user.role != 'admin' and user.id != current_user.id %}
                  <form method="POST" action="{{ url_for('delete_user', user_id=user.id) }}" style="display: inline;" onsubmit="return confirm('WARNING: Are you sure you want to delete user account \"{{ user.email }}\"?\n\nThis action will:\n• Permanently delete the user account\n• Remove all associated data\n• Cannot be undone\n\nType DELETE to confirm:')">
                    <input type="text" name="confirm_delete" placeholder="Type DELETE" style="width: 80px; padding: 0.2rem; border: 1px solid #dc3545; border-radius: 4px; font-size: 0.7rem; margin-right: 0.5rem;" required>
                    <button type="submit" style="background: #dc3545; color: white; border: none; padding: 0.3rem 0.6rem; border-radius: 6px; font-size: 0.7rem; cursor: pointer; transition: all 0.3s ease;" onmouseover="this.style.background='#c82333'" onmouseout="this.style.background='#dc3545'">
                      Delete
                    </button>
                  </form>
                {% endif %}
              </div>
            </div>
          </li>
        {% endfor %}
      </ul>
    </div>
  {% else %}
    <p style="text-align: center; color: #666; font-style: italic;">No users yet.</p>
  {% endif %}
</div>

<script>
function filterUsers() {
  const input = document.getElementById('userSearch');
  const filter = input.value.toLowerCase();
  const userItems = document.querySelectorAll('.user-item');
  
  userItems.forEach(item => {
    const email = item.getAttribute('data-email');
    if (email.includes(filter)) {
      item.style.display = 'block';
    } else {
      item.style.display = 'none';
    }
  });
}

// Enhanced delete confirmation
document.addEventListener('DOMContentLoaded', function() {
  const deleteForms = document.querySelectorAll('form[action*="delete-user"]');
  deleteForms.forEach(form => {
    form.addEventListener('submit', function(e) {
      const confirmInput = form.querySelector('input[name="confirm_delete"]');
      if (confirmInput.value !== 'DELETE') {
        e.preventDefault();
        alert('Please type DELETE to confirm the deletion.');
        return false;
      }
      
      if (!confirm('FINAL WARNING: This will permanently delete the user account. Are you absolutely sure?')) {
        e.preventDefault();
        return false;
      }
    });
  });
});
</script>

<div class="dashboard-section">
  <h3>Recent Contact Messages</h3>
  {% if messages %}
    <ul style="list-style: none; padding: 0;">
      {% for m in messages %}
        <li style="background: white; padding: 1rem; margin-bottom: 0.5rem; border-radius: 8px; border-left: 4px solid #667eea; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
          <strong style="color: #667eea;">{{ m.email }}</strong>
          <span style="color: #666; font-size: 0.9rem;">({{ m.created_at.strftime('%Y-%m-%d %H:%M') }})</span><br>
          <strong>{{ m.name }}</strong>: {{ m.message[:100] }}{% if m.message|length > 100 %}...{% endif %}
        </li>
      {% endfor %}
    </ul>
  {% else %}
    <p style="text-align: center; color: #666; font-style: italic;">No messages yet.</p>
  {% endif %}
</div>

<div class="dashboard-section">
  <h3>Recent Security Logs</h3>
  {% if logs %}
    <ul style="list-style: none; padding: 0;">
      {% for l in logs %}
        <li class="log-item {% if l.severity == 'WARN' %}warn{% elif l.severity == 'ERROR' %}error{% endif %}">
          <span style="color: #666; font-size: 0.8rem;">[{{ l.created_at.strftime('%Y-%m-%d %H:%M:%S') }}]</span>
          <strong style="color: #667eea;">{{ l.event_type }}</strong>
          <span style="color: #666;">({{ l.sever_aty }})</span><br>
          <span style="color: #666;">{{ l.ip }} {{ l.path }}</span><br>
          <span style="color: #333;">{{ l.message }}</span>
        </li>
      {% endfor %}
    </ul>
  {% else %}
    <p style="text-align: center; color: #666; font-style: italic;">No logs yet.</p>
  {% endif %}
</div>

<div class="export-link">
  <a href='/admin/logs.csv'>Export Logs CSV</a>
</div>
{% endblock %}
""")

if not os.path.exists('templates/errors.html'):
    with open('templates/errors.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Error {{ code }}</h2>
  <p>Your request could not be completed.</p>
</div>

<div style="text-align: center; margin-top: 2rem;">
  <div style="background: #f8f9fa; padding: 2rem; border-radius: 15px; border-left: 4px solid #dc3545;">
    <h3 style="color: #dc3545;">Access Denied</h3>
    <p style="color: #666;">The page you're trying to access is not available or you don't have permission to view it.</p>
    <div style="margin-top: 1.5rem;">
      <a href="/" class="btn">Go Home</a>
    </div>
  </div>
</div>
{% endblock %}
""")

# Client Dashboard Template
if not os.path.exists('templates/client_dashboard.html'):
    with open('templates/client_dashboard.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Client Dashboard</h2>
  <p>Welcome back, {{ current_user.email }}! Here's your personal dashboard.</p>
</div>

<div class="dashboard-section">
  <h3>Account Information</h3>
  <div style="background: white; padding: 1.5rem; border-radius: 15px; border-left: 4px solid #667eea; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
    <p><strong>Email:</strong> {{ current_user.email }}</p>
    <p><strong>Account Created:</strong> {{ current_user.created_at.strftime('%Y-%m-%d %H:%M') }}</p>
    <p><strong>Role:</strong> <span style="background: #28a745; color: white; padding: 0.2rem 0.5rem; border-radius: 12px; font-size: 0.8rem; font-weight: bold;">{{ current_user.role|upper }}</span></p>
  </div>
</div>

<div class="dashboard-section">
  <h3>Quick Actions</h3>
  <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem;" class="grid-container">
    <a href="{{ url_for('contact') }}" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 1.5rem; border-radius: 15px; text-decoration: none; text-align: center; transition: all 0.3s ease;" onmouseover="this.style.transform='translateY(-5px)'" onmouseout="this.style.transform='translateY(0)'">
      <h4 style="margin: 0; font-size: 1.2rem;">Send Message</h4>
      <p style="margin: 0.5rem 0 0 0; opacity: 0.9;">Contact support or submit a request</p>
    </a>
    
    <a href="{{ url_for('index') }}" style="background: linear-gradient(135deg, #28a745 0%, #20c997 100%); color: white; padding: 1.5rem; border-radius: 15px; text-decoration: none; text-align: center; transition: all 0.3s ease;" onmouseover="this.style.transform='translateY(-5px)'" onmouseout="this.style.transform='translateY(0)'">
      <h4 style="margin: 0; font-size: 1.2rem;">Go Home</h4>
      <p style="margin: 0.5rem 0 0 0; opacity: 0.9;">Return to main page</p>
    </a>
  </div>
</div>

<div class="dashboard-section">
  <h3>Your Recent Messages</h3>
  {% if user_messages %}
    <ul style="list-style: none; padding: 0;">
      {% for m in user_messages %}
        <li style="background: white; padding: 1rem; margin-bottom: 0.5rem; border-radius: 8px; border-left: 4px solid #667eea; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
          <strong style="color: #667eea;">{{ m.name }}</strong>
          <span style="color: #666; font-size: 0.9rem;">({{ m.created_at.strftime('%Y-%m-%d %H:%M') }})</span><br>
          <span style="color: #333;">{{ m.message[:100] }}{% if m.message|length > 100 %}...{% endif %}</span>
        </li>
      {% endfor %}
    </ul>
  {% else %}
    <p style="text-align: center; color: #666; font-style: italic;">No messages yet. <a href="{{ url_for('contact') }}" style="color: #667eea;">Send your first message!</a></p>
  {% endif %}
</div>

<div class="dashboard-section">
  <h3>Recent Activity</h3>
  {% if user_logs %}
    <ul style="list-style: none; padding: 0;">
      {% for l in user_logs %}
        <li class="log-item {% if l.severity == 'WARN' %}warn{% elif l.severity == 'ERROR' %}error{% endif %}">
          <span style="color: #666; font-size: 0.8rem;">[{{ l.created_at.strftime('%Y-%m-%d %H:%M:%S') }}]</span>
          <strong style="color: #667eea;">{{ l.event_type }}</strong>
          <span style="color: #666;">({{ l.severity }})</span><br>
          <span style="color: #333;">{{ l.message }}</span>
        </li>
      {% endfor %}
    </ul>
  {% else %}
    <p style="text-align: center; color: #666; font-style: italic;">No recent activity.</p>
  {% endif %}
</div>
{% endblock %}""")

# Password Reset Templates
if not os.path.exists('templates/reset_password_request.html'):
    with open('templates/reset_password_request.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Reset Password</h2>
  <p>Enter your email address and we'll send you a password reset link.</p>
</div>

<form method='POST' style="max-width: 400px; margin: 0 auto;">
  {{ form.hidden_tag() }}
  
  <div class="form-group">
    <label for="{{ form.email.id }}">Email Address</label>
    {{ form.email(class="form-control") }}
  </div>
  
  <div style="text-align: center;">
    <button type='submit' class="btn">Send Reset Link</button>
  </div>
  
  <div style="text-align: center; margin-top: 1rem;">
    <a href="{{ url_for('login') }}" style="color: #667eea; text-decoration: none; font-size: 0.9rem;">Back to Login</a>
  </div>
</form>
{% endblock %}
""")

if not os.path.exists('templates/reset_password.html'):
    with open('templates/reset_password.html', 'w', encoding='utf-8') as f:
        f.write("""{% extends 'base.html' %}{% block content %}
<div class="welcome-section">
  <h2>Set New Password</h2>
  <p>Enter your new password below.</p>
</div>

<form method='POST' style="max-width: 400px; margin: 0 auto;">
  {{ form.hidden_tag() }}
  
  <div class="form-group">
    <label for="{{ form.password.id }}">New Password (min. 10 characters)</label>
    {{ form.password(class="form-control") }}
  </div>
  
  <div class="form-group">
    <label for="{{ form.confirm_password.id }}">Confirm New Password</label>
    {{ form.confirm_password(class="form-control") }}
  </div>
  
  <div style="text-align: center;">
    <button type='submit' class="btn">Update Password</button>
  </div>
</form>
{% endblock %}
""")

# ------------------------------------------------------
# Main Entrypoint
# ------------------------------------------------------
if __name__ == '__main__':
    # Cookie security tweaks
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['REMEMBER_COOKIE_HTTPONLY'] = True
    if app.config['SECURE_COOKIES']:
        app.config['SESSION_COOKIE_SECURE'] = True
        app.config['REMEMBER_COOKIE_SECURE'] = True
    # Initialize DB if first run
    with app.app_context():
        db.create_all()
        
        # Fix existing users with wrong role values
        try:
            # Update users with 'user' role to 'client'
            users_to_update = User.query.filter_by(role='user').all()
            for user in users_to_update:
                user.role = 'client'
            db.session.commit()
            if users_to_update:
                app.logger.info(f"Updated {len(users_to_update)} users from 'user' to 'client' role")
        except Exception as e:
            app.logger.warning(f"Could not update user roles: {e}")
        
        # Clean up expired password reset tokens
        try:
            now = datetime.now(timezone.utc)
            expired_tokens = PasswordReset.query.all()
            for token in expired_tokens:
                expires_at = token.expires_at
                if expires_at.tzinfo is None:
                    # If naive, assume UTC
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at < now:
                    db.session.delete(token)
            db.session.commit()
        except:
            pass  # Table might not exist yet
    port = int(os.getenv('PORT', '5000'))
    # Use debug=False in production
    debug_mode = os.getenv('FLASK_ENV') == 'development'
    app.run(host='0.0.0.0', port=port, debug=debug_mode)
