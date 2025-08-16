@echo off
setlocal enabledelayedexpansion

REM Sensi Secure Web App - Docker Deployment Script (Windows)
REM This script automates the Docker deployment process

echo 🐳 Sensi Secure Web App - Docker Deployment
echo =============================================

REM Check if Docker is running
docker info >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker is not running. Please start Docker Desktop first.
    pause
    exit /b 1
)

REM Check if Docker Compose is available
docker-compose --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker Compose is not installed. Please install it first.
    pause
    exit /b 1
)

REM Function to display usage
:show_usage
echo Usage: %0 [COMMAND] [MODE]
echo.
echo Commands:
echo   start     - Start the application
echo   stop      - Stop the application
echo   restart   - Restart the application
echo   build     - Build the Docker image
echo   logs      - Show application logs
echo   status    - Show container status
echo   clean     - Clean up containers and images
echo   update    - Update and restart the application
echo   help      - Show this help message
echo.
echo Modes:
echo   prod      - Production mode (default)
echo   dev       - Development mode with live reload
echo.
echo Examples:
echo   %0 start      # Start in production mode
echo   %0 start dev  # Start in development mode with live reload
echo   %0 logs       # View logs
echo   %0 restart    # Restart the application
goto :eof

REM Function to start the application
:start_app
set MODE=%~2
if "%MODE%"=="" set MODE=prod
if "%MODE%"=="prod" (
    echo 🚀 Starting Sensi Secure Web App in PRODUCTION mode...
    if not exist "data" mkdir data
    if not exist "var" mkdir var
    if not exist "templates" mkdir templates
    docker-compose up -d --build
) else if "%MODE%"=="dev" (
    echo 🚀 Starting Sensi Secure Web App in DEVELOPMENT mode with LIVE RELOAD...
    if not exist "data" mkdir data
    if not exist "var" mkdir var
    if not exist "templates" mkdir templates
    docker-compose -f docker-compose.dev.yml up -d --build
) else (
    echo ❌ Invalid mode: %MODE%. Use 'prod' or 'dev'.
    goto :show_usage
)

if errorlevel 1 (
    echo ❌ Failed to start application
    pause
    exit /b 1
)
echo ✅ Application started successfully in %MODE% mode!
echo 🌐 Access your app at: http://localhost:5000
if "%MODE%"=="dev" (
    echo 🔄 DEVELOPMENT MODE: Code changes will reflect immediately!
)
echo 📊 Check status with: %0 status
echo 📝 View logs with: %0 logs
goto :eof

REM Function to stop the application
:stop_app
echo 🛑 Stopping Sensi Secure Web App...
docker-compose down
docker-compose -f docker-compose.dev.yml down
echo ✅ Application stopped successfully!
goto :eof

REM Function to restart the application
:restart_app
echo 🔄 Restarting Sensi Secure Web App...
docker-compose restart
docker-compose -f docker-compose.dev.yml restart
echo ✅ Application restarted successfully!
goto :eof

REM Function to build the image
:build_app
echo 🔨 Building Docker image...
docker-compose build --no-cache
docker-compose -f docker-compose.dev.yml build --no-cache
echo ✅ Image built successfully!
goto :eof

REM Function to show logs
:show_logs
echo 📝 Showing application logs...
docker-compose logs -f sensi-webapp
docker-compose -f docker-compose.dev.yml logs -f sensi-webapp-dev
goto :eof

REM Function to show status
:show_status
echo 📊 Container Status:
echo.
echo Production containers:
docker-compose ps
echo.
echo Development containers:
docker-compose -f docker-compose.dev.yml ps
echo.
echo 🔍 Health Check:
curl -s http://localhost:5000/ >nul 2>&1
if errorlevel 1 (
    echo ❌ Application is not responding
) else (
    echo ✅ Application is healthy and responding
)
goto :eof

REM Function to clean up
:clean_up
echo 🧹 Cleaning up containers and images...
docker-compose down --rmi all
docker-compose -f docker-compose.dev.yml down --rmi all
docker system prune -f
echo ✅ Cleanup completed!
goto :eof

REM Function to update the application
:update_app
echo 🔄 Updating application...
docker-compose down
docker-compose -f docker-compose.dev.yml down
if exist ".git" (
    echo 📥 Pulling latest code...
    git pull
)
docker-compose up -d --build
echo ✅ Application updated and restarted successfully!
goto :eof

REM Main script logic
if "%1"=="" goto show_usage
if "%1"=="help" goto show_usage
if "%1"=="--help" goto show_usage
if "%1"=="-h" goto show_usage
if "%1"=="start" goto start_app
if "%1"=="stop" goto stop_app
if "%1"=="restart" goto restart_app
if "%1"=="build" goto build_app
if "%1"=="logs" goto show_logs
if "%1"=="status" goto show_status
if "%1"=="clean" goto clean_up
if "%1"=="update" goto update_app

echo ❌ Unknown command: %1
echo.
goto show_usage
