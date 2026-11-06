# Hidden launcher for the research universe data refresh (Task Scheduler safe; CHG-2026-11-023).
# Runs, in order and stopping at the first failure:
#   scripts/research/build_research_universe.py      perpetual daily bars + data/universe/binance_perp_index100_v1.json
#   scripts/research/research_universe_derivatives.py funding settlements + daily metrics of the members
#   scripts/research/build_research_panels.py         data/research/universe100/factor_panel_u100_*.db
# Research data only: nothing touches signals, sizing or trading.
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

foreach ($step in @("build_research_universe.py", "research_universe_derivatives.py", "build_research_panels.py")) {
    & $Py (Join-Path $Root "scripts\research\$step")
    $code = $LASTEXITCODE
    if ($code -ne 0) { exit $code }
}
exit 0
