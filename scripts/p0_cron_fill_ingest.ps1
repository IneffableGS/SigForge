# P0: ingest Freqtrade fills into evaluation ledger (every 5-15 min)
# Usage: powershell -File scripts/p0_cron_fill_ingest.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

sig-forge admin fill-ingest
