# Hidden launcher for the experimental trader monitor (EXPERIMENTAL-LIVE-2026-11-04; Task Scheduler safe).
# Every run: status, and on the cumulative stop a reduce-only flatten plus a P0 e-mail. Mainnet is
# watched only once the trader has orders there; the only automatic mainnet action is that flatten.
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
& $Py $Script monitor --env demo
$code = $LASTEXITCODE
if (Test-Path (Join-Path $Root "data\experimental_live\mainnet\ledger.jsonl")) {
    & $Py $Script monitor --env mainnet --confirm-live
    if ($LASTEXITCODE -ne 0) { $code = $LASTEXITCODE }
}
exit $code
