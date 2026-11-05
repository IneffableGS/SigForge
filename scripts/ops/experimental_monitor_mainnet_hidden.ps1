# Hidden launcher for the 5-minute mainnet monitor of the experimental trader (HG-UNATTENDED-1105; Task Scheduler safe).
# Does nothing until the trader has orders on mainnet; then status, and on the cumulative stop a reduce-only
# flatten plus a P0 e-mail.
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

if (-not (Test-Path (Join-Path $Root "data\experimental_live\mainnet\ledger.jsonl"))) { exit 0 }
& $Py (Join-Path $Root "scripts\ops\experimental_trader.py") monitor --env mainnet --confirm-live
exit $LASTEXITCODE
