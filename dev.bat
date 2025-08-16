@echo off
REM Sensi Secure Web App - Development Script (Windows Batch)
REM Simple Docker commands for development

echo 🐳 Sensi Secure Web App - Development Mode
echo ================================================

REM Check if Docker is running
docker info >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker is not running. Please start Docker Desktop first.
    pause
    exit /b 1
)

echo 🚀 Building and starting development container...
docker-compose up --build -d sensi-dev

if errorlevel 1 (
    echo ❌ Failed to start container. Check Docker logs.
    pause
    exit /b 1
)

echo ✅ Development container started!
echo 🌐 App available at: http://localhost:5000
echo 📊 View logs: docker-compose logs -f sensi-dev
echo.
echo 🔄 To rebuild on changes, run: docker-compose up --build sensi-dev
echo 🛑 To stop: docker-compose down
echo.

REM Show logs
echo 📊 Starting logs (Press Ctrl+C to stop)...
docker-compose logs -f sensi-dev

pause
