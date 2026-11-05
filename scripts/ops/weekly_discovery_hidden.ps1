# Hidden launcher for the weekly automated discovery (Task Scheduler safe; CHG-2026-11-023).
# Runs scripts/research/weekly_discovery.py, which refuses (exit 2) unless the research panels were
# rebuilt within 36 h by SigForge-Research-Universe. Exploratory research only.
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

& $Py (Join-Path $Root "scripts\research\weekly_discovery.py") @args
exit $LASTEXITCODE
