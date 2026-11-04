# Hidden launcher for the crypto 20 index refresh (Task Scheduler safe; CHG-2026-11-013).
# Rebuilds data/universe/binance_index20_v1.json (the month in force for every collector and
# the /api display tiers) and then the index research panels. python.exe inside a hidden
# PowerShell console inherits that hidden console, so no window flashes on the desktop.
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$Py = $null
try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
if (-not $Py) {
    $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $fallback) { $Py = $fallback }
}
if (-not $Py) {
    Write-Host "FATAL: python not found on PATH"
    exit 127
}

& $Py (Join-Path $Root "scripts\research\build_crypto_index.py") @args
$code = $LASTEXITCODE
if ($code -ne 0) { exit $code }
& $Py (Join-Path $Root "scripts\research\build_index_panels.py")
exit $LASTEXITCODE
