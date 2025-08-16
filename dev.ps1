# Sensi Secure Web App - Development Script (Windows PowerShell)
# Automatically rebuilds and restarts Docker container on code changes

param(
    [switch]$NoWatch
)

Write-Host "🐳 Starting Sensi Secure Web App in Development Mode" -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green

# Check if Docker is running
try {
    docker info | Out-Null
} catch {
    Write-Host "❌ Docker is not running. Please start Docker Desktop first." -ForegroundColor Red
    exit 1
}

# Function to cleanup containers
function Cleanup {
    Write-Host "🧹 Cleaning up containers..." -ForegroundColor Yellow
    docker-compose down
    exit 0
}

# Function to rebuild and restart
function RebuildAndRestart {
    Write-Host "🔄 Rebuilding and restarting container..." -ForegroundColor Cyan
    docker-compose down
    docker-compose build --no-cache sensi-dev
    docker-compose up -d sensi-dev
    
    Write-Host "✅ Container rebuilt and restarted!" -ForegroundColor Green
    Write-Host "🌐 App available at: http://localhost:5000" -ForegroundColor Green
    Write-Host "📊 Logs: docker-compose logs -f sensi-dev" -ForegroundColor Green
}

# Function to watch for changes using PowerShell
function WatchChanges {
    Write-Host "👀 Watching for code changes..." -ForegroundColor Yellow
    Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
    
    # Create a file system watcher
    $watcher = New-Object System.IO.FileSystemWatcher
    $watcher.Path = Get-Location
    $watcher.Filter = "*.py"
    $watcher.IncludeSubdirectories = $true
    $watcher.EnableRaisingEvents = $true
    
    # Define the action to take when a change is detected
    $action = {
        $path = $Event.SourceEventArgs.FullPath
        $changeType = $Event.SourceEventArgs.ChangeType
        $timestamp = Get-Date -Format "HH:mm:ss"
        
        # Skip certain directories
        if ($path -match "instance|var|__pycache__|\.git") {
            return
        }
        
        Write-Host "📝 Change detected at $timestamp: $changeType in $path" -ForegroundColor Magenta
        Write-Host "🔄 Rebuilding container..." -ForegroundColor Cyan
        
        # Rebuild and restart
        docker-compose down
        docker-compose build --no-cache sensi-dev
        docker-compose up -d sensi-dev
        
        Write-Host "✅ Container rebuilt and restarted!" -ForegroundColor Green
    }
    
    # Register the event handlers
    Register-ObjectEvent $watcher "Changed" -Action $action | Out-Null
    Register-ObjectEvent $watcher "Created" -Action $action | Out-Null
    Register-ObjectEvent $watcher "Deleted" -Action $action | Out-Null
    Register-ObjectEvent $watcher "Renamed" -Action $action | Out-Null
    
    Write-Host "✅ File watcher started!" -ForegroundColor Green
    
    # Keep the script running
    try {
        while ($true) {
            Start-Sleep -Seconds 1
        }
    } catch {
        # Cleanup on exit
        Unregister-Event -SourceIdentifier $watcher.Name
        $watcher.EnableRaisingEvents = $false
        $watcher.Dispose()
        Cleanup
    }
}

# Main execution
Write-Host "🚀 Building and starting development container..." -ForegroundColor Cyan
docker-compose up --build -d sensi-dev

Write-Host "✅ Development container started!" -ForegroundColor Green
Write-Host "🌐 App available at: http://localhost:5000" -ForegroundColor Green
Write-Host "📊 View logs: docker-compose logs -f sensi-dev" -ForegroundColor Green

if (-not $NoWatch) {
    Write-Host "🔄 Auto-rebuild: Enabled (will restart on code changes)" -ForegroundColor Green
    Write-Host ""
    WatchChanges
} else {
    Write-Host "🔄 Auto-rebuild: Disabled (use -NoWatch to disable)" -ForegroundColor Yellow
    Write-Host "Press Ctrl+C to stop the container" -ForegroundColor Yellow
    
    try {
        # Keep container running
        docker-compose logs -f sensi-dev
    } catch {
        Cleanup
    }
}
