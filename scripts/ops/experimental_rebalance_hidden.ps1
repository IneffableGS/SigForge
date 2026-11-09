# Hidden launcher for the unattended weekly rebalance of the experimental trader (Task Scheduler safe).
# demo: HG-EXEC-INFRA-1105 decision 4. mainnet: HG-UNATTENDED-1105 (CHG-2026-11-022), only while the signed
# scope allows it and after the owner's first attended mainnet rebalance; the trader enforces both.
# A stale or empty book, an expired scope, a silent monitor, too little margin, a price far from yesterday's
# close, a plan beyond the per-run caps or an order failure sends a P0 e-mail and stops; nothing is retried.
param([ValidateSet("demo", "mainnet")][string]$Environment = "demo")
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
# A run started at boot (StartWhenAvailable) would find the 5-minute monitor's status stale and be refused:
# refresh it first (a running monitor makes this a no-op; CHG-2026-11-042).
# After sleep every missed task starts at once, the index refresh (which writes the daily bars one symbol at a
# time) with this one: wait up to 30 minutes for every member's bar of yesterday, placing nothing meanwhile.
$Wait = @("--wait-for-data-minutes", "30")
if ($Environment -eq "mainnet") {
    & $Py $Script monitor --env mainnet --confirm-live
    & $Py $Script unattended-rebalance --env mainnet --confirm-live @Wait
} else {
    & $Py $Script monitor --env demo
    & $Py $Script unattended-rebalance --env demo @Wait
}
exit $LASTEXITCODE
