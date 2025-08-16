# 🐳 Docker Deployment Guide for Sensi Secure Web App

This guide explains how to deploy your Sensi Secure Web App using Docker.

## 📋 Prerequisites

- Docker installed on your system
- Docker Compose installed
- At least 2GB of available RAM
- Port 5000 available (or change in docker-compose.yml)

## 🚀 Quick Start

### 1. Build and Run

```bash
# Build the Docker image
docker-compose build

# Start the application
docker-compose up -d

# Check status
docker-compose ps
```

### 2. Access the Application

- **Main App**: http://localhost:5000
- **Health Check**: http://localhost:5000/ (should show the home page)

### 3. View Logs

```bash
# View application logs
docker-compose logs -f sensi-webapp

# View all logs
docker-compose logs -f
```

## 🔧 Configuration

### Environment Variables

Copy `env.example` to `.env` and customize:

```bash
cp env.example .env
```

Key variables to update:
- `SECRET_KEY`: Generate a strong random string
- `MAIL_USERNAME` & `MAIL_PASSWORD`: For email functionality
- `DATABASE_URL`: Database connection string

### Production Settings

For production deployment:

1. **Update SECRET_KEY**:
   ```bash
   # Generate a strong secret key
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

2. **Enable HTTPS**:
   ```yaml
   # In docker-compose.yml
   environment:
     - SECURE_COOKIES=true
   ```

3. **Use Production Database**:
   ```yaml
   environment:
     - DATABASE_URL=postgresql://user:pass@host/db
   ```

## 🗄️ Data Persistence

The application stores data in mounted volumes:
- `./data`: Database files
- `./var`: Log files
- `./templates`: HTML templates

**Important**: These directories are created automatically and persist between container restarts.

## 🔒 Security Features

- **Non-root user**: Application runs as `app` user
- **Health checks**: Automatic container health monitoring
- **Security headers**: CSP, XSS protection, frame options
- **CSRF protection**: Built-in CSRF token validation
- **Rate limiting**: Login attempt throttling

## 📊 Monitoring

### Health Check
```bash
# Check container health
docker-compose ps

# Manual health check
curl http://localhost:5000/
```

### Logs
```bash
# Application logs
docker-compose logs sensi-webapp

# Real-time logs
docker-compose logs -f sensi-webapp
```

## 🛠️ Maintenance

### Update Application
```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### Backup Data
```bash
# Backup database and logs
tar -czf sensi-backup-$(date +%Y%m%d).tar.gz data/ var/
```

### Clean Up
```bash
# Remove old containers and images
docker-compose down --rmi all
docker system prune -f
```

## 🚨 Troubleshooting

### Common Issues

1. **Port Already in Use**:
   ```bash
   # Change port in docker-compose.yml
   ports:
     - "5001:5000"  # Use port 5001 instead
   ```

2. **Permission Errors**:
   ```bash
   # Fix volume permissions
   sudo chown -R $USER:$USER data/ var/
   ```

3. **Container Won't Start**:
   ```bash
   # Check logs
   docker-compose logs sensi-webapp
   
   # Check container status
   docker-compose ps
   ```

### Debug Mode

For development/debugging:

```bash
# Run in foreground with logs
docker-compose up

# Access container shell
docker-compose exec sensi-webapp bash
```

## 🌐 Production Deployment

### With Nginx Reverse Proxy

```bash
# Start with nginx
docker-compose --profile production up -d
```

This will:
- Start the web app on port 5000 (internal)
- Start nginx on ports 80/443 (external)
- Provide SSL termination and load balancing

### SSL/HTTPS Setup

1. **Generate SSL certificates**:
   ```bash
   mkdir ssl
   # Place your SSL certificates in ssl/ directory
   ```

2. **Update nginx.conf** for HTTPS:
   ```nginx
   server {
       listen 443 ssl;
       ssl_certificate /etc/nginx/ssl/cert.pem;
       ssl_certificate_key /etc/nginx/ssl/key.pem;
       # ... rest of config
   }
   ```

## 📈 Scaling

### Horizontal Scaling
```bash
# Scale to multiple instances
docker-compose up -d --scale sensi-webapp=3
```

### Load Balancer
Use nginx or a dedicated load balancer:
```yaml
# In docker-compose.yml
services:
  nginx:
    # ... nginx config
    depends_on:
      - sensi-webapp
```

## 🔍 Performance Tuning

### Resource Limits
```yaml
# In docker-compose.yml
services:
  sensi-webapp:
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '0.5'
        reservations:
          memory: 512M
          cpus: '0.25'
```

### Database Optimization
- Use PostgreSQL/MySQL for production
- Configure connection pooling
- Set appropriate timeouts

## 📚 Additional Resources

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Reference](https://docs.docker.com/compose/)
- [Flask Production Deployment](https://flask.palletsprojects.com/en/2.3.x/deploying/)

## 🆘 Support

If you encounter issues:
1. Check the logs: `docker-compose logs sensi-webapp`
2. Verify environment variables
3. Check container health: `docker-compose ps`
4. Ensure ports are available
5. Verify Docker and Docker Compose versions

---

**Happy Deploying! 🚀**
