# Hidden launcher for the account event stream (成交事件流; HG-EXEC-INFRA-1105 step 1a; Task Scheduler safe).
# Read-only: user data stream -> data/account_events/<env>/, REST backfill on every (re)connect.
# Single instance per environment: a start while one is alive exits at once.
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

$Script = Join-Path $Root "scripts\ops\account_event_stream.py"
if ($Environment -eq "mainnet") {
    & $Py $Script run --env mainnet --confirm-live
} else {
    & $Py $Script run --env demo
}
exit $LASTEXITCODE
