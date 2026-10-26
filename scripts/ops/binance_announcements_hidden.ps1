# Hidden launcher for scripts/ops/sync_binance_announcements.py (Task Scheduler safe, OI-36).
# python.exe inside a hidden PowerShell console inherits that hidden console,
# so no window flashes on the desktop (same pattern as accumulate_derivatives_hidden.ps1).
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

& $Py (Join-Path $PSScriptRoot "sync_binance_announcements.py") @args
exit $LASTEXITCODE
