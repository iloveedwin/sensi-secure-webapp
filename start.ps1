Write-Host "Starting Sensi Secure Web App..." -ForegroundColor Green
Write-Host ""
Write-Host "Make sure you have installed the requirements first:" -ForegroundColor Yellow
Write-Host "pip install -r requirements.txt" -ForegroundColor Cyan
Write-Host ""
Write-Host "Starting application on http://localhost:5000" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host ""
try {
    python app.py
} catch {
    Write-Host "Error starting application. Make sure Python is installed and requirements are installed." -ForegroundColor Red
    Write-Host "Press any key to continue..." -ForegroundColor Yellow
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
}
