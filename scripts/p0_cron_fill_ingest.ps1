# P0: ingest Freqtrade fills into evaluation ledger (every 5-15 min)
# Usage: powershell -File scripts/p0_cron_fill_ingest.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$sigForge = Get-Command sig-forge -ErrorAction SilentlyContinue
if ($sigForge) {
    & sig-forge admin fill-ingest
} else {
    python -m sigforge.cli.main admin fill-ingest
}
