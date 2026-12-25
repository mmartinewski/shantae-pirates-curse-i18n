<#
.SYNOPSIS
Gera o executavel Windows standalone que aplica o patch PT-BR.

.DESCRIPTION
Requer Python 3.10+ e PyInstaller (pip install pyinstaller).
O patch.json do locale e embutido no executavel; o usuario final nao precisa
de Python nem do patch.json separado. O arquivo ShantaeCurse.data original
v1.03 continua sendo necessario.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_patch_exe.ps1
#>
[CmdletBinding()]
param(
    [string]$Locale = "pt-BR",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$patch = Join-Path $root "dist\$Locale\patch.json"
if (-not (Test-Path -LiteralPath $patch)) {
    throw "Patch nao encontrado: $patch. Rode 'python -m pipeline.gerar_patch' antes."
}

$work = Join-Path $root "reports\pyinstaller_build"
New-Item -ItemType Directory -Force -Path $work | Out-Null
$outdir = Join-Path $root "dist\$Locale"
$exeName = "aplicar_patch_$Locale"

Write-Host "Gerando $exeName.exe (patch embutido: $patch)" -ForegroundColor Cyan
& $Python -m PyInstaller `
    --noconfirm --clean --onefile --console `
    --name $exeName `
    --add-data "$patch;." `
    --paths "$root" `
    --distpath "$outdir" `
    --workpath $work `
    --specpath $work `
    "$root\tools\aplicar_patch_exe.py"
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller falhou (codigo $LASTEXITCODE). Instale com: python -m pip install pyinstaller"
}

$exe = Join-Path $outdir "$exeName.exe"
if (-not (Test-Path -LiteralPath $exe)) {
    throw "Executavel nao encontrado depois do build: $exe"
}
$sizeMb = [math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 2)
Write-Host "Executavel gerado: $exe ($sizeMb MB)" -ForegroundColor Green
