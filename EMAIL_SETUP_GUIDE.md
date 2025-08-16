# 📧 Email Setup Guide - Sensi Secure Web App

## Overview
This guide will help you set up real email functionality for password reset in your Sensi Secure Web App. Once configured, users will receive actual emails with password reset links instead of just seeing tokens in the database.

## 🚀 Quick Setup (Gmail)

### Step 1: Enable 2-Factor Authentication
1. Go to [Google Account Security](https://myaccount.google.com/security)
2. Click "2-Step Verification" and enable it
3. This is required to generate App Passwords

### Step 2: Generate App Password
1. Go to [App Passwords](https://myaccount.google.com/apppasswords)
2. Select "Mail" and "Other (Custom name)"
3. Enter a name like "Sensi Web App"
4. Click "Generate"
5. **Copy the 16-character password** (you won't see it again!)

### Step 3: Create Environment File
1. Copy `env_template.txt` to `.env`
2. Fill in your email details:

```bash
# .env file
MAIL_USERNAME=your_email@gmail.com
MAIL_PASSWORD=your_16_char_app_password
MAIL_FROM=your_email@gmail.com
```

### Step 4: Test Email Functionality
1. Restart your Docker container: `docker-compose down && docker-compose up --build -d sensi-dev`
2. Go to `http://localhost:5000/reset-password`
3. Enter your email address
4. Check your inbox for the password reset email!

## 🔧 Alternative Email Providers

### SendGrid (Free Tier: 100 emails/day)
```bash
MAIL_SERVER=smtp.sendgrid.net
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=apikey
MAIL_PASSWORD=your_sendgrid_api_key
```

### Mailgun (Free Tier: 5,000 emails/month)
```bash
MAIL_SERVER=smtp.mailgun.org
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=your_mailgun_username
MAIL_PASSWORD=your_mailgun_password
```

### Outlook/Hotmail
```bash
MAIL_SERVER=smtp-mail.outlook.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=your_email@outlook.com
MAIL_PASSWORD=your_password
```

## 🐳 Docker Configuration

### Environment Variables in Docker
The Docker setup automatically reads from your `.env` file:

```yaml
# docker-compose.yml
environment:
  - MAIL_USERNAME=${MAIL_USERNAME}
  - MAIL_PASSWORD=${MAIL_PASSWORD}
  - MAIL_FROM=${MAIL_FROM}
env_file:
  - .env
```

### Testing in Docker
```bash
# Rebuild with new email settings
docker-compose down
docker-compose up --build -d sensi-dev

# Check logs for email status
docker-compose logs -f sensi-dev
```

## 📧 Email Templates

### Current Template Features:
- **HTML formatting** with styled button
- **Direct link** to password reset page
- **Fallback URL** for copy-paste
- **24-hour expiration** warning
- **Security notice** for unintended requests

### Customizing Email Content:
Edit the email template in `app.py` around line 390:

```python
body = f"""
<html>
<body>
    <h2>Password Reset Request</h2>
    <p>Hello,</p>
    <p>You have requested a password reset for your Sensi Secure Web App account.</p>
    <p>Click the link below to reset your password:</p>
    <p><a href="{reset_url}" style="background-color: #007bff; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Reset Password</a></p>
    <p>Or copy and paste this URL into your browser:</p>
    <p>{reset_url}</p>
    <p><strong>This link expires in 24 hours.</strong></p>
    <p>If you didn't request this reset, please ignore this email.</p>
    <p>Best regards,<br>Sensi Secure Web App Team</p>
</body>
</html>
"""
```

## 🚨 Troubleshooting

### Common Issues:

#### 1. "Email not configured" Warning
**Problem**: Email credentials not set in `.env` file
**Solution**: Create `.env` file with proper email settings

#### 2. "Authentication failed" Error
**Problem**: Wrong password or username
**Solution**: 
- Use App Password, not regular password
- Check username format (email address)
- Verify 2FA is enabled

#### 3. "Connection refused" Error
**Problem**: Firewall or network blocking SMTP
**Solution**: 
- Check if port 587 is open
- Try different port (465 for SSL)
- Use different email provider

#### 4. "Less secure app access" Error
**Problem**: Google blocking login
**Solution**: 
- Use App Passwords (recommended)
- Or enable "Less secure app access" (not recommended)

### Debug Commands:
```bash
# Check email configuration
docker-compose exec sensi-dev env | grep MAIL

# Test email sending manually
docker-compose exec sensi-dev python -c "
from app import send_email
print(send_email('test@example.com', 'Test', 'Test email'))
"

# View email logs
docker-compose logs sensi-dev | grep -i email
```

## 🔒 Security Best Practices

### Email Security:
- ✅ **Use App Passwords** instead of regular passwords
- ✅ **Enable 2-Factor Authentication** on email accounts
- ✅ **Use environment variables** (not hardcoded in code)
- ✅ **Regular password rotation** for email accounts
- ✅ **Monitor email logs** for suspicious activity

### Application Security:
- ✅ **Rate limiting** on password reset requests
- ✅ **Token expiration** (24 hours)
- ✅ **One-time use tokens**
- ✅ **Audit logging** of all reset attempts
- ✅ **No email enumeration** (same message for all emails)

## 📊 Monitoring & Logging

### Email Events Logged:
- `PASSWORD_RESET_EMAIL_SENT` - Email delivered successfully
- `PASSWORD_RESET_EMAIL_FAILED` - Email delivery failed
- `PASSWORD_RESET_REQUEST` - Reset requested
- `PASSWORD_RESET_SUCCESS` - Password changed

### View Logs:
```bash
# Real-time logs
docker-compose logs -f sensi-dev

# Filter email events
docker-compose logs sensi-dev | grep -i "password_reset\|email"

# Export logs
docker-compose logs sensi-dev > app.log
```

## 🎯 Next Steps

1. **Set up your email credentials** in `.env` file
2. **Test the password reset** functionality
3. **Customize email templates** if needed
4. **Monitor email delivery** in logs
5. **Set up production email** provider for deployment

## 🆘 Support

If you encounter issues:

1. Check the troubleshooting section above
2. Verify your `.env` file configuration
3. Check Docker logs for error messages
4. Test with a different email provider
5. Ensure your email account supports SMTP

---

**Happy Emailing! 📧✨**
