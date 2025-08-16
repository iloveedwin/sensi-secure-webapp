#!/bin/bash

# Sensi Secure Web App - Docker Deployment Script
# This script automates the Docker deployment process

set -e  # Exit on any error

echo "🐳 Sensi Secure Web App - Docker Deployment"
echo "============================================="

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker first."
    exit 1
fi

# Check if Docker Compose is available
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed. Please install it first."
    exit 1
fi

# Function to display usage
show_usage() {
    echo "Usage: $0 [COMMAND]"
    echo ""
    echo "Commands:"
    echo "  start     - Start the application"
    echo "  stop      - Stop the application"
    echo "  restart   - Restart the application"
    echo "  build     - Build the Docker image"
    echo "  logs      - Show application logs"
    echo "  status    - Show container status"
    echo "  clean     - Clean up containers and images"
    echo "  update    - Update and restart the application"
    echo "  help      - Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 start      # Start the application"
    echo "  $0 logs       # View logs"
    echo "  $0 restart    # Restart the application"
}

# Function to start the application
start_app() {
    echo "🚀 Starting Sensi Secure Web App..."
    
    # Create necessary directories
    mkdir -p data var templates
    
    # Build and start
    docker-compose up -d --build
    
    echo "✅ Application started successfully!"
    echo "🌐 Access your app at: http://localhost:5000"
    echo "📊 Check status with: $0 status"
    echo "📝 View logs with: $0 logs"
}

# Function to stop the application
stop_app() {
    echo "🛑 Stopping Sensi Secure Web App..."
    docker-compose down
    echo "✅ Application stopped successfully!"
}

# Function to restart the application
restart_app() {
    echo "🔄 Restarting Sensi Secure Web App..."
    docker-compose restart
    echo "✅ Application restarted successfully!"
}

# Function to build the image
build_app() {
    echo "🔨 Building Docker image..."
    docker-compose build --no-cache
    echo "✅ Image built successfully!"
}

# Function to show logs
show_logs() {
    echo "📝 Showing application logs..."
    docker-compose logs -f sensi-webapp
}

# Function to show status
show_status() {
    echo "📊 Container Status:"
    docker-compose ps
    
    echo ""
    echo "🔍 Health Check:"
    if curl -s http://localhost:5000/ > /dev/null; then
        echo "✅ Application is healthy and responding"
    else
        echo "❌ Application is not responding"
    fi
}

# Function to clean up
clean_up() {
    echo "🧹 Cleaning up containers and images..."
    docker-compose down --rmi all
    docker system prune -f
    echo "✅ Cleanup completed!"
}

# Function to update the application
update_app() {
    echo "🔄 Updating application..."
    
    # Stop current containers
    docker-compose down
    
    # Pull latest code (if using git)
    if [ -d ".git" ]; then
        echo "📥 Pulling latest code..."
        git pull
    fi
    
    # Rebuild and start
    docker-compose up -d --build
    
    echo "✅ Application updated and restarted successfully!"
}

# Main script logic
case "${1:-help}" in
    start)
        start_app
        ;;
    stop)
        stop_app
        ;;
    restart)
        restart_app
        ;;
    build)
        build_app
        ;;
    logs)
        show_logs
        ;;
    status)
        show_status
        ;;
    clean)
        clean_up
        ;;
    update)
        update_app
        ;;
    help|--help|-h)
        show_usage
        ;;
    *)
        echo "❌ Unknown command: $1"
        echo ""
        show_usage
        exit 1
        ;;
esac
