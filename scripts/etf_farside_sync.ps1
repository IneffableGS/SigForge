# Scrape Farside ETF tables → data/etf_flow/*.json (daily after US market close)
# Usage: powershell -File scripts/etf_farside_sync.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
wscript.exe //Nologo "$PSScriptRoot\_sigforge_launch.vbs" admin etf-sync-farside
