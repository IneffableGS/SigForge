# Testnet stack gap checklist — run from repo root
# Full daily gate checklist: docs/ops/daily-gate-checklist.md
# Automated: powershell -File scripts/daily_gate_check.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "=== Testnet Stack Status ===" -ForegroundColor Cyan

Write-Host "`n[0] FT instance + wrong bridge"
powershell -File "$PSScriptRoot\freqtrade_ensure_single.ps1" 2>&1 | ForEach-Object { Write-Host "  $_" }
if (Test-Path "data/data/sigforge_signals.db") {
    Write-Host "  WARN: stale wrong-path bridge data/data/sigforge_signals.db — run cleanup_wrong_signal_db_path.ps1" -ForegroundColor Yellow
}

Write-Host "`n[1] Bridge health"
python -m sigforge.cli.main admin freqtrade-health
if ($LASTEXITCODE -ne 0) { $bridgeOk = $false } else { $bridgeOk = $true }

Write-Host "`n[2] Fill ingest (dry run)"
python -m sigforge.cli.main admin fill-ingest

Write-Host "`n[3] Alpha report + sample progress"
$json = python -m sigforge.cli.main admin alpha-report --json | Out-String
Write-Host $json

try {
    $report = $json | ConvertFrom-Json
    $sp = $report.sample_progress
    if ($sp) {
        Write-Host "`n--- Gate checklist ---" -ForegroundColor Yellow
        Write-Host ("  live_alpha:     {0}/{1}" -f $sp.live_count, $sp.min_samples)
        Write-Host ("  gate_ready:     {0}" -f $sp.gate_ready)
        Write-Host ("  soak:           {0}/{1} days (ready={2})" -f $sp.soak_days, $sp.soak_days_target, $sp.soak_ready)
        if ($sp.message) { Write-Host ("  note:           {0}" -f $sp.message) }
    }
} catch {
    Write-Host "  (parse sample_progress manually from JSON above)"
}

Write-Host "`n[4] Next steps if gate_ready=false:"
Write-Host "  - Terminal A: sf serve"
Write-Host "  - Terminal B: sf admin freqtrade-start --testnet  (run printed command)"
Write-Host "  - Task Scheduler: scripts/fill_ingest_job.ps1 every 10 min"
Write-Host "  - Generate trades: sf trade BTC/USDT --confirm (when signal passes gate)"
