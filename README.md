# Sensi Secure Web App

A hardened Flask web application with comprehensive security features, authentication, and audit logging.

## 🚀 Features

### Security Features
- **Authentication & Authorization**: bcrypt password hashing, role-based access (admin/user)
- **CSRF Protection**: Flask-WTF CSRF tokens on all forms
- **Input Validation**: XSS and SQL injection pattern detection with logging
- **Rate Limiting**: Exponential backoff lockout on failed login attempts
- **Security Headers**: CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy
- **Secure Cookies**: HttpOnly, SameSite, configurable secure flags
- **Audit Logging**: Comprehensive logging of all security events

### Core Functionality
- User registration and login system
- Contact form with message storage
- Admin dashboard with message and log viewing
- CSV export of audit logs
- Persistent SQLite database
- Rotating file logs

## 🛠️ Installation

### Prerequisites
- Python 3.8+
- pip

### Setup
1. Clone or download the project
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set environment variables (optional):
   ```bash
   export SECRET_KEY="your-secret-key-here"
   export DATABASE_URL="sqlite:///sensi.db"
   export SESSION_LIFETIME_MIN="20"
   export ALLOW_SELF_REGISTER="true"
   export SECURE_COOKIES="false"
   export CSP_ENABLED="true"
   ```

## 🚀 Running the Application

### Development Mode
```bash
python app.py
```

The app will run on `http://localhost:5000`

### Production Mode
```bash
export FLASK_ENV=production
export FLASK_DEBUG=0
python app.py
```

## 🔐 First Run

1. **Register the first user**: The first user to register automatically becomes an admin
2. **Login**: Use your credentials to access the admin dashboard
3. **View logs**: Check the admin dashboard for security events and contact messages

## 📁 Project Structure

```
Sensi_Company/
├── app.py                 # Main application file
├── requirements.txt       # Python dependencies
├── README.md             # This file
├── var/                  # Runtime directories (auto-created)
│   ├── log/             # Application logs
│   └── uploads/         # File uploads (future use)
├── templates/            # HTML templates (auto-created)
└── sensi.db             # SQLite database (auto-created)
```

## 🔒 Security Features Explained

### Authentication & Authorization
- **bcrypt**: Industry-standard password hashing with salt
- **Role-based access**: Admin and user roles with different permissions
- **Session management**: Configurable session lifetime and secure cookie settings

### CSRF Protection
- **Flask-WTF**: Automatic CSRF token generation and validation
- **Form protection**: All POST forms are protected against CSRF attacks

### Input Validation
- **XSS Detection**: Pattern matching for common XSS attempts
- **SQL Injection Detection**: Basic SQL injection pattern detection
- **Input sanitization**: All inputs are validated and sanitized

### Rate Limiting
- **Exponential backoff**: Failed login attempts trigger increasing lockout periods
- **IP-based tracking**: Lockouts are tracked per username/IP combination
- **Configurable thresholds**: Adjustable backoff periods

### Security Headers
- **Content Security Policy (CSP)**: Restricts resource loading
- **X-Frame-Options**: Prevents clickjacking attacks
- **X-Content-Type-Options**: Prevents MIME type sniffing
- **Referrer-Policy**: Controls referrer information

### Audit Logging
- **Comprehensive tracking**: All security events, logins, and user actions
- **IP tracking**: Client IP addresses are logged for security analysis
- **User agent logging**: Browser and device information for threat analysis
- **CSV export**: Admin can export logs for external analysis

## 🌐 Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | `dev_secret_change_me` | Flask secret key for sessions |
| `DATABASE_URL` | `sqlite:///sensi.db` | Database connection string |
| `SESSION_LIFETIME_MIN` | `20` | Session timeout in minutes |
| `ALLOW_SELF_REGISTER` | `true` | Allow public user registration |
| `SECURE_COOKIES` | `false` | Enable secure cookie flags (HTTPS) |
| `CSP_ENABLED` | `true` | Enable Content Security Policy |
| `MAX_CONTENT_LENGTH` | `2097152` | Maximum file upload size (2MB) |
| `PORT` | `5000` | Application port |

## 🐳 Docker Ready

The application is designed to be Docker-ready:
- Binds to `0.0.0.0` for container networking
- Uses environment variables for configuration
- Non-root friendly design
- Creates necessary directories automatically

## 📊 Database Models

### User
- Email, password hash, role, creation timestamp
- Role-based access control (admin/user)

### ContactMessage
- Name, email, message content, IP address, timestamp
- Used for contact form submissions

### AuditLog
- Comprehensive security event logging
- User ID, IP, user agent, path, event type, severity, message

### FailedLogin
- Tracks failed login attempts for rate limiting
- Username, IP, failure count, lockout timing

## 🚨 Security Best Practices

1. **Change the default secret key** in production
2. **Use HTTPS** in production (set `SECURE_COOKIES=true`)
3. **Monitor audit logs** regularly for suspicious activity
4. **Regular security updates** for dependencies
5. **Database backups** for audit trail preservation

## 🔍 Monitoring & Maintenance

### Log Files
- **Application logs**: `var/log/sensi.log` (rotating, 1MB max, 3 backups)
- **Database logs**: All security events stored in `AuditLog` table

### Admin Dashboard
- Recent contact messages
- Security event logs
- CSV export functionality
- User management (future enhancement)

## 🤝 Contributing

This is a starter template. Enhancements could include:
- User management interface
- Advanced threat detection
- API rate limiting
- File upload security
- Two-factor authentication
- Database migration support

## 📄 License

This project is provided as-is for educational and development purposes.

## ⚠️ Disclaimer

This application includes security features but should be thoroughly tested and customized for production use. Security is an ongoing process requiring regular updates and monitoring.
