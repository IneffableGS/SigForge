# SigForge daily factor + alpha pipeline (Windows Task Scheduler / manual)
# Run from repo root:  powershell -File scripts/daily_factor_pipeline.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "[1/6] universe refresh"
python -m sigforge.cli.main universe refresh

Write-Host "[2/6] factor compute (fast tier)"
python -m sigforge.cli.main factor compute --profile factor_research --limit 80 --with-daily

Write-Host "[3/6] factor leaderboard"
python -m sigforge.cli.main factor leaderboard --profile factor_research --save

Write-Host "[4/6] scan dry-run + whitelist sync"
python -m sigforge.cli.main scan --profile live_alpha --dry-run --sync-whitelist --top 5

Write-Host "[5/6] fill ingest (freqtrade backend)"
python -m sigforge.cli.main admin fill-ingest

Write-Host "[6/6] alpha report + sample progress"
python -m sigforge.cli.main admin alpha-report
python -m sigforge.cli.main admin alpha-report --push-feishu

Write-Host "done."
