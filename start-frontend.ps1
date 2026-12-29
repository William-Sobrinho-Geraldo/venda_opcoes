# Start React/Vite Frontend (http://localhost:5173)
$ErrorActionPreference = "Stop"
$frontendDir = Join-Path $PSScriptRoot "venda_opcoes_frontEnd"

Push-Location $frontendDir
try {
    Write-Host "Iniciando Covered Call Analyzer UI em http://localhost:5173 ..." -ForegroundColor Green
    npm run dev
} finally {
    Pop-Location
}
