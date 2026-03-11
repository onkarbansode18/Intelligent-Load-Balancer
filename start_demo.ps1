$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

function Start-Component {
    param(
        [string]$Title,
        [string]$Command,
        [string]$WorkingDir = $projectRoot
    )

    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location '$WorkingDir'; `$host.UI.RawUI.WindowTitle = '$Title'; $Command"
    )
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Starting Intelligent Load Balancer Stack" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "Starting Backend Services..." -ForegroundColor Green

Start-Component -Title "Load Balancer" -Command "python load_balancer.py"
Start-Sleep -Seconds 2

Start-Component -Title "Server 1" -Command "python server1.py"
Start-Component -Title "Server 2" -Command "python server2.py"
Start-Component -Title "Server 3" -Command "python server3.py"
Start-Sleep -Seconds 2

Start-Component -Title "API Server" -Command "python api_server.py"
Start-Sleep -Seconds 2

Write-Host "Starting Frontend..." -ForegroundColor Green
Start-Component -Title "Frontend - React UI" -Command "npm run dev" -WorkingDir "$projectRoot\frontend-react"

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "All services started!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Frontend URL: http://localhost:5173" -ForegroundColor Yellow
Write-Host "Load Balancer: 127.0.0.1:5000" -ForegroundColor Yellow
Write-Host "API Server: http://127.0.0.1:8000" -ForegroundColor Yellow
Write-Host ""

