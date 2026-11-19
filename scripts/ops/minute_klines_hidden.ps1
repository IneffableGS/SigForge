# Hidden launcher for scripts/research/sync_minute_klines_daily.py (Task Scheduler safe).
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$Py = $null
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $VenvPy) { $Py = $VenvPy }
if (-not $Py) {
    try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
}
if (-not $Py) {
    Write-Host "FATAL: python not found"
    exit 127
}

& $Py (Join-Path $PSScriptRoot "..\research\sync_minute_klines_daily.py") @args
exit $LASTEXITCODE
