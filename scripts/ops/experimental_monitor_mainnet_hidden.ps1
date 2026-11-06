# Hidden launcher for the 5-minute mainnet monitor of the experimental trader (HG-UNATTENDED-1105; Task Scheduler safe).
# Runs from registration on, before the first mainnet order: status (read-only; the attended plan and the
# unattended run refuse new risk without a fresh monitor status), and on the cumulative stop a reduce-only
# flatten plus a P0 e-mail (owner 2026-11-05: the attended path runs the unattended checks).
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

& $Py (Join-Path $Root "scripts\ops\experimental_trader.py") monitor --env mainnet --confirm-live
exit $LASTEXITCODE
