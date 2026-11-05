# Hidden launcher for the unattended weekly rebalance of the experimental trader, demo only
# (HG-EXEC-INFRA-1105 decision 4, inside EXPERIMENTAL-LIVE-2026-11-04; Task Scheduler safe).
# One run: plan and execute the H-LOWVOL-1W book differences on the Binance demo venue. A stale or
# empty book, an expired scope or an order failure sends a P0 e-mail and stops; nothing is retried.
# STOP present: stands still. Mainnet is refused by the trader itself.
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

$Script = Join-Path $Root "scripts\ops\experimental_trader.py"
& $Py $Script unattended-rebalance --env demo
exit $LASTEXITCODE
