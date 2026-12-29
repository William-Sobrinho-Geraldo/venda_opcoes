# Start FastAPI Backend (http://localhost:8000 | Swagger: /docs)
#
# Detecta um interpretador Python utilizável, nesta ordem:
#   1) .venv/venv local do backend   2) py -3.12   3) py -3   4) python no PATH.
# NÃO instala Python nem dependências automaticamente: apenas orienta o que rodar.

$ErrorActionPreference = "Stop"

$backendDir    = Join-Path $PSScriptRoot "venda_opcoes_backEnd"
$venvPython    = Join-Path $backendDir ".venv\Scripts\python.exe"
$venvPythonAlt = Join-Path $backendDir "venv\Scripts\python.exe"

function Test-PythonCode {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string]$Code,
        [string[]]$Arguments = @()
    )
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $testArgs = @($Arguments) + @("-c", $Code)
        & $Executable @testArgs 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
    finally {
        $ErrorActionPreference = $prevEAP
    }
}

# 1) Virtualenv local do backend (preferencial).
#    Um .venv cujo Python base foi removido/movido existe em disco, mas falha com
#    "No Python at ...". Por isso validamos executando, e não apenas com Test-Path.
$pythonExe  = $null
$pythonArgs = @()

foreach ($candidate in @($venvPython, $venvPythonAlt)) {
    if (Test-Path $candidate) {
        if (Test-PythonCode -Executable $candidate -Code "import sys") {
            $pythonExe  = $candidate
            $pythonArgs = @()
            break
        }
        else {
            Write-Warning "Virtualenv encontrado em '$candidate', mas está quebrado (o Python base não existe mais). Tentando outros interpretadores..."
        }
    }
}

# 2) py -3.12, py -3 ou python no PATH.
if (-not $pythonExe) {
    foreach ($candidate in @(
        @("py", "-3.12"),
        @("py", "-3"),
        @("python")
    )) {
        $exe  = $candidate[0]
        $args = @()
        if ($candidate.Count -gt 1) { $args = $candidate[1..($candidate.Count - 1)] }
        if (Test-PythonCode -Executable $exe -Arguments $args -Code "import sys") {
            $pythonExe  = $exe
            $pythonArgs = $args
            break
        }
    }
}

if (-not $pythonExe) {
    Write-Host ""
    Write-Host "Nenhum interpretador Python utilizável foi encontrado." -ForegroundColor Red
    Write-Host ""
    Write-Host "Instale o Python 3.12+ (https://www.python.org/downloads/) e depois crie" -ForegroundColor Yellow
    Write-Host "o ambiente virtual do backend manualmente:" -ForegroundColor Yellow
    Write-Host "  cd venda_opcoes_backEnd"
    Write-Host "  py -3.12 -m venv .venv          (ou: python -m venv .venv)"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    Write-Host ""
    return
}

# Se caiu em um Python do sistema (sem .venv), verifica se as dependências existem.
if ($pythonExe -ne $venvPython -and $pythonExe -ne $venvPythonAlt) {
    if (-not (Test-PythonCode -Executable $pythonExe -Arguments $pythonArgs -Code "import fastapi, uvicorn")) {
        Write-Host ""
        Write-Host "Interpretador encontrado ($pythonExe $($pythonArgs -join ' ')), mas as dependências" -ForegroundColor Red
        Write-Host "do backend (fastapi/uvicorn) não estão instaladas nele." -ForegroundColor Red
        Write-Host ""
        Write-Host "Recomendado: criar o ambiente virtual do backend manualmente:" -ForegroundColor Yellow
        Write-Host "  cd venda_opcoes_backEnd"
        Write-Host "  $pythonExe $($pythonArgs -join ' ') -m venv .venv"
        Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
        Write-Host ""
        return
    }
    Write-Warning "Usando '$pythonExe $($pythonArgs -join ' ')' (o .venv não está disponível ou está quebrado)."
}

Push-Location $backendDir
try {
    Write-Host "Iniciando Covered Call Analyzer API em http://localhost:8000 ..." -ForegroundColor Green
    $uvicornArgs = @($pythonArgs) + @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload")
    & $pythonExe @uvicornArgs
}
finally {
    Pop-Location
}
