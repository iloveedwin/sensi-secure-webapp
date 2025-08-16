# Deploy to Render - Step by Step Guide

## Prerequisites
1. A GitHub account
2. Your Flask app code pushed to a GitHub repository

## Step 1: Prepare Your Repository
Make sure your code is pushed to GitHub with these files:
- `app.py` (your Flask application)
- `requirements.txt` (with gunicorn and psycopg2-binary)
- `render.yaml` (deployment configuration)
- `start.sh` (start script)

## Step 2: Deploy to Render

### Option A: Using render.yaml (Recommended)
1. Go to [render.com](https://render.com) and sign up/login
2. Click "New +" and select "Blueprint"
3. Connect your GitHub repository
4. Render will automatically detect the `render.yaml` file
5. Click "Apply" to deploy

### Option B: Manual Deployment
1. Go to [render.com](https://render.com) and sign up/login
2. Click "New +" and select "Web Service"
3. Connect your GitHub repository
4. Configure the service:
   - **Name**: `sensi-secure-webapp`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python app.py`
   - **Plan**: Free

## Step 3: Set Environment Variables
In your Render dashboard, go to Environment and add:

### Required Variables:
- `SECRET_KEY`: Generate a secure random string
- `DATABASE_URL`: Will be auto-filled from the database service

### Optional Variables:
- `MAIL_USERNAME`: Your Gmail address (for password reset emails)
- `MAIL_PASSWORD`: Your Gmail app password
- `SECURE_COOKIES`: `true` (for HTTPS)
- `CSP_ENABLED`: `true` (for security headers)

## Step 4: Create Database
1. In Render dashboard, click "New +" and select "PostgreSQL"
2. Name it `sensi-db`
3. Choose Free plan
4. Copy the connection string to your web service's `DATABASE_URL` environment variable

## Step 5: Deploy
1. Click "Deploy" in your web service
2. Wait for the build to complete
3. Your app will be available at `https://your-app-name.onrender.com`

## Important Notes

### Free Tier Limitations:
- **Cold Starts**: Your app sleeps after 15 minutes of inactivity
- **Build Time**: Limited to 500 minutes per month
- **Bandwidth**: 100GB per month

### Security Features:
- HTTPS is automatically enabled
- Environment variables are encrypted
- Database connections are secure

### Monitoring:
- View logs in the Render dashboard
- Set up alerts for downtime
- Monitor resource usage

## Troubleshooting

### Common Issues:
1. **Build Failures**: Check requirements.txt and Python version
2. **Database Connection**: Verify DATABASE_URL format
3. **Port Issues**: Render automatically sets PORT environment variable
4. **Cold Starts**: First request after inactivity may take 10-30 seconds

### Debug Mode:
- Set `FLASK_ENV=development` in environment variables for debug mode
- Only use in development, not production

## Next Steps
1. Set up a custom domain (optional)
2. Configure email settings for password reset
3. Set up monitoring and alerts
4. Consider upgrading to paid plan for better performance

## Support
- [Render Documentation](https://render.com/docs)
- [Render Community](https://community.render.com)
- [Flask Documentation](https://flask.palletsprojects.com/)
