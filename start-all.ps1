# Launch both Backend and Frontend in separate PowerShell windows
$root = $PSScriptRoot
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$root\start-backend.ps1`""
Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$root\start-frontend.ps1`""
Write-Host "Servidores iniciados! Backend: http://localhost:8000/docs | Frontend: http://localhost:5173" -ForegroundColor Cyan
