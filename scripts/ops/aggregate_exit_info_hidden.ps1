# Hidden launcher for the daily H-EXITINFO-1 aggregates (CHG-2026-11-052). Data only.
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$Py = $null
try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
if (-not $Py) {
    $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $fallback) { $Py = $fallback }
}
if (-not $Py) { Write-Host "FATAL: python not found on PATH"; exit 127 }
& $Py (Join-Path $Root "scripts\ops\aggregate_exit_info.py")
exit $LASTEXITCODE
