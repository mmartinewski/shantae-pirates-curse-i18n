<#
.SYNOPSIS
Instala o Ollama no Windows e baixa o modelo de traducao.

.DESCRIPTION
- Detecta o Ollama (PATH ou pasta padrao do instalador).
- Se faltar, instala via winget ou pelo instalador oficial OllamaSetup.exe.
- Sobe o servidor local (ollama serve) se necessario.
- Baixa o modelo (padrao: translategemma:12b).
- Faz um teste rapido de geracao.

.PARAMETER Model
Modelo Ollama a baixar. Padrao: translategemma:12b.

.PARAMETER NoInstall
Nao tenta instalar o Ollama; apenas verifica.

.PARAMETER SkipPull
Nao baixa o modelo (util quando ja esta em cache).

.PARAMETER NoStart
Nao inicia o servidor Ollama automaticamente.

.PARAMETER CheckOnly
Somente verifica instalacao, servidor e modelo; nao instala, nao inicia e nao baixa.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_ollama.ps1 -CheckOnly
#>
[CmdletBinding()]
param(
    [string]$Model = "translategemma:12b",
    [switch]$NoInstall,
    [switch]$SkipPull,
    [switch]$NoStart,
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$OllamaUrl = "http://127.0.0.1:11434"

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Find-OllamaExe {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { return $cmd.Source }
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"),
        (Join-Path $env:ProgramFiles "Ollama\ollama.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Ollama\ollama.exe")
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Test-OllamaServer {
    try {
        Invoke-RestMethod -Uri "$OllamaUrl/api/tags" -TimeoutSec 2 | Out-Null
        return $true
    } catch {
        return $false
    }
}

$exe = Find-OllamaExe

if (-not $exe) {
    Write-Step "Ollama nao encontrado"
    if ($NoInstall -or $CheckOnly) {
        Write-Host "Instale manualmente em https://ollama.com/download/windows ou rode este script sem -NoInstall/-CheckOnly." -ForegroundColor Yellow
        exit 1
    }

    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Step "Instalando Ollama via winget (pode pedir confirmacao/administrador)"
        & winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
    } else {
        Write-Step "Baixando o instalador oficial do Ollama"
        $installer = Join-Path $env:TEMP "OllamaSetup.exe"
        Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $installer -UseBasicParsing
        Write-Step "Executando o instalador (modo silencioso)"
        Start-Process -FilePath $installer -ArgumentList "/VERYSILENT", "/NORESTART" -Wait
    }

    # Atualiza o PATH desta sessao com o que o instalador registrou.
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = ($machinePath, $userPath -join ";")
    $exe = Find-OllamaExe
    if (-not $exe) {
        Write-Host "Ollama nao encontrado depois da instalacao. Feche e reabra o terminal e rode novamente." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Ollama: $exe" -ForegroundColor Green
try { Write-Host ((& $exe --version) -join " ") } catch {}

$serverUp = Test-OllamaServer
if (-not $serverUp) {
    if ($CheckOnly -or $NoStart) {
        Write-Host "Servidor Ollama nao esta respondendo em $OllamaUrl." -ForegroundColor Yellow
        if ($CheckOnly) {
            Write-Host "Inicie com 'ollama serve' ou abra o app do Ollama e rode novamente." -ForegroundColor Yellow
            exit 1
        }
    } else {
        Write-Step "Iniciando o servidor Ollama em segundo plano"
        Start-Process -FilePath $exe -ArgumentList "serve" -WindowStyle Hidden
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            if (Test-OllamaServer) { $serverUp = $true; break }
        }
        if (-not $serverUp) {
            Write-Host "O servidor Ollama nao subiu em $OllamaUrl. Verifique se o app do Ollama esta aberto ou rode 'ollama serve'." -ForegroundColor Red
            exit 1
        }
    }
}
if ($serverUp) {
    Write-Host "Servidor Ollama: OK ($OllamaUrl)" -ForegroundColor Green
}

$listOutput = ""
try { $listOutput = (& $exe list 2>&1 | Out-String) } catch {}
$hasModel = $false
if ($listOutput) {
    $hasModel = [bool]($listOutput -match [regex]::Escape($Model))
}

if (-not $hasModel) {
    if ($CheckOnly) {
        Write-Host "Modelo '$Model' nao encontrado. Rode o script sem -CheckOnly para baixar." -ForegroundColor Yellow
        exit 1
    }
    if ($SkipPull) {
        Write-Host "Modelo '$Model' nao encontrado, mas -SkipPull foi informado." -ForegroundColor Red
        exit 1
    }
    Write-Step "Baixando o modelo $Model (pode levar alguns minutos)"
    & $exe pull $Model
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Falha ao baixar o modelo $Model." -ForegroundColor Red
        exit 1
    }
    $listOutput = (& $exe list 2>&1 | Out-String)
    if ($listOutput -notmatch [regex]::Escape($Model)) {
        Write-Host "O modelo $Model nao apareceu em 'ollama list'." -ForegroundColor Red
        exit 1
    }
}
Write-Host "Modelo '$Model': OK" -ForegroundColor Green

if (-not $CheckOnly -and -not $SkipPull) {
    Write-Step "Testando geracao com o modelo"
    $body = @{
        model    = $Model
        stream   = $false
        messages = @(@{ role = "user"; content = "Responda apenas: OK" })
    } | ConvertTo-Json -Depth 5
    try {
        $resp = Invoke-RestMethod -Uri "$OllamaUrl/api/chat" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 180
        Write-Host "Resposta: $($resp.message.content)" -ForegroundColor Green
    } catch {
        Write-Host "Aviso: falha no teste de geracao: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

Write-Step "Pronto para traduzir"
Write-Host "Modelo pronto: $Model" -ForegroundColor Green
Write-Host "Exemplo: python -m pipeline.traduzir_completo --modelo $Model" -ForegroundColor Green
