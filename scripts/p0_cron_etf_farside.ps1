# P0: scrape Farside ETF tables → data/etf_flow/*.json (daily after US market close)
# Usage: powershell -File scripts/p0_cron_etf_farside.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
wscript.exe //Nologo "$PSScriptRoot\_sigforge_launch.vbs" admin etf-sync-farside
