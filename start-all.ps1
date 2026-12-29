# Launch both Backend and Frontend in separate PowerShell windows.
# Usa -ArgumentList como string única com aspas escapadas para que o caminho
# do -File (inclusive com espaços) funcione no Windows PowerShell 5.1 e no pwsh.
$root = $PSScriptRoot
$backendScript  = Join-Path $root "start-backend.ps1"
$frontendScript = Join-Path $root "start-frontend.ps1"

Start-Process powershell.exe -ArgumentList "-NoExit -ExecutionPolicy Bypass -File `"$backendScript`""
Start-Sleep -Seconds 2
Start-Process powershell.exe -ArgumentList "-NoExit -ExecutionPolicy Bypass -File `"$frontendScript`""

Write-Host "Servidores iniciados! Backend: http://localhost:8000/docs | Frontend: http://localhost:5173" -ForegroundColor Cyan
