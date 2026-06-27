# P0 gap checklist — run from repo root
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "=== P0 Status ===" -ForegroundColor Cyan

Write-Host "`n[1] Bridge health"
sig-forge admin freqtrade-health
if ($LASTEXITCODE -ne 0) { $bridgeOk = $false } else { $bridgeOk = $true }

Write-Host "`n[2] Fill ingest (dry run)"
sig-forge admin fill-ingest

Write-Host "`n[3] Alpha report + sample progress"
$json = sig-forge admin alpha-report --json | Out-String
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
Write-Host "  - Terminal A: sig-forge serve"
Write-Host "  - Terminal B: sig-forge admin freqtrade-start --testnet  (run printed command)"
Write-Host "  - Task Scheduler: scripts/p0_cron_fill_ingest.ps1 every 10 min"
Write-Host "  - Generate trades: sig-forge trade BTC/USDT --confirm (when signal passes gate)"
