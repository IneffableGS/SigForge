# Hidden launcher for phase13_accumulate.py (Task Scheduler safe).
# pythonw has no console, so any console child (e.g. `cmd /c ver` triggered by
# pandas/platform.uname at import time) creates a NEW visible console window
# that flashes on the desktop. python.exe launched inside a hidden PowerShell
# console inherits that hidden console, so nothing appears on screen.
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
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

& $Py (Join-Path $PSScriptRoot "phase13_accumulate.py") @args
exit $LASTEXITCODE
