# Start React/Vite Frontend (http://localhost:5173)
#
# Detecta o gerenciador de pacotes pelo lockfile (yarn.lock -> yarn,
# package-lock.json -> npm). Se node_modules/.bin/vite.cmd não existir,
# apenas orienta o comando de instalação (NÃO instala automaticamente).

$ErrorActionPreference = "Stop"

$frontendDir = Join-Path $PSScriptRoot "venda_opcoes_frontEnd"
$viteCmd = Join-Path $frontendDir "node_modules\.bin\vite.cmd"
$viteSh  = Join-Path $frontendDir "node_modules\.bin\vite"

# Gerenciador de pacotes conforme o lockfile presente.
if (Test-Path (Join-Path $frontendDir "yarn.lock")) {
    $pm    = "yarn"
    $pmCmd = "yarn.cmd"
}
elseif (Test-Path (Join-Path $frontendDir "package-lock.json")) {
    $pm    = "npm"
    $pmCmd = "npm.cmd"
}
else {
    $pm    = "npm"
    $pmCmd = "npm.cmd"
}

Push-Location $frontendDir
try {
    if (-not (Test-Path $viteCmd) -and -not (Test-Path $viteSh)) {
        Write-Host ""
        Write-Host "Dependências do frontend não encontradas (node_modules ausente)." -ForegroundColor Red
        Write-Host ""
        Write-Host "Rode manualmente, dentro da pasta 'venda_opcoes_frontEnd':" -ForegroundColor Yellow
        Write-Host "  $pm install" -ForegroundColor Yellow
        Write-Host ""
        Write-Host "E depois execute este script novamente." -ForegroundColor Yellow
        return
    }

    Write-Host "Iniciando Covered Call Analyzer UI em http://localhost:5173 ..." -ForegroundColor Green
    & $pmCmd run dev
}
finally {
    Pop-Location
}
