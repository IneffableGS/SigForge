# Ingest Freqtrade fills into evaluation ledger (every 5-15 min via Task Scheduler)
# Usage: powershell -File scripts/fill_ingest_job.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
wscript.exe //Nologo "$PSScriptRoot\_sigforge_launch.vbs" admin fill-ingest
