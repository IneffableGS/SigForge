# Hidden launcher for `sf admin forecast-eval` (Task Scheduler safe, HG-FIX-1026E D5).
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

& $Py -m sigforge.cli.main admin forecast-eval --json @args
exit $LASTEXITCODE
