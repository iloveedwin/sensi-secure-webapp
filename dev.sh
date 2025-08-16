#!/bin/bash

# Sensi Secure Web App - Development Script
# Automatically rebuilds and restarts Docker container on code changes

set -e

echo "🐳 Starting Sensi Secure Web App in Development Mode"
echo "=================================================="

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker Desktop first."
    exit 1
fi

# Function to cleanup containers
cleanup() {
    echo "🧹 Cleaning up containers..."
    docker-compose down
    exit 0
}

# Trap Ctrl+C to cleanup
trap cleanup SIGINT

# Function to rebuild and restart
rebuild_and_restart() {
    echo "🔄 Rebuilding and restarting container..."
    docker-compose down
    docker-compose build --no-cache sensi-dev
    docker-compose up -d sensi-dev
    
    echo "✅ Container rebuilt and restarted!"
    echo "🌐 App available at: http://localhost:5000"
    echo "📊 Logs: docker-compose logs -f sensi-dev"
}

# Function to watch for changes
watch_changes() {
    echo "👀 Watching for code changes..."
    echo "Press Ctrl+C to stop"
    
    # Use fswatch on macOS/Linux, or fallback to inotifywait
    if command -v fswatch >/dev/null 2>&1; then
        # macOS
        fswatch -o . --exclude='.*' --exclude='instance/' --exclude='var/' --exclude='__pycache__/' | while read f; do
            echo "📝 Change detected, rebuilding..."
            rebuild_and_restart
        done
    elif command -v inotifywait >/dev/null 2>&1; then
        # Linux
        while inotifywait -r -e modify,create,delete,move . --exclude='.*' --exclude='instance/' --exclude='var/' --exclude='__pycache__/'; do
            echo "📝 Change detected, rebuilding..."
            rebuild_and_restart
        done
    else
        echo "⚠️  No file watcher available. Please install fswatch (macOS) or inotify-tools (Linux)"
        echo "   Or manually rebuild with: docker-compose up --build sensi-dev"
    fi
}

# Main execution
echo "🚀 Building and starting development container..."
docker-compose up --build -d sensi-dev

echo "✅ Development container started!"
echo "🌐 App available at: http://localhost:5000"
echo "📊 View logs: docker-compose logs -f sensi-dev"
echo "🔄 Auto-rebuild: Enabled (will restart on code changes)"
echo ""

# Start watching for changes
watch_changes
