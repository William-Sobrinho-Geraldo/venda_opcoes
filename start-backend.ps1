# Start FastAPI Backend (http://localhost:8000 | Swagger: /docs)
$ErrorActionPreference = "Stop"
$backendDir = Join-Path $PSScriptRoot "venda_opcoes_backEnd"
$venvPy = Join-Path $backendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPy)) {
    Write-Host "Ambiente virtual não encontrado em $venvPy. Consulte o README.md." -ForegroundColor Red
    exit 1
}

Push-Location $backendDir
try {
    Write-Host "Iniciando Covered Call Analyzer API em http://localhost:8000 ..." -ForegroundColor Green
    & $venvPy -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
} finally {
    Pop-Location
}
