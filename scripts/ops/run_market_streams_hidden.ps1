# Hidden launcher for run_market_streams.py (Task Scheduler safe).
# python.exe inside a hidden PowerShell console inherits that hidden console,
# so no window flashes on the desktop (same pattern as phase13_accumulate_hidden.ps1).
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

& $Py (Join-Path $PSScriptRoot "run_market_streams.py") --daemon @args
exit $LASTEXITCODE
