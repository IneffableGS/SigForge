# P0 one-time / daily init — bridge, FT keys, health
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "[p0_init] fix FT network (aiodns + ccxt testnet config)"
powershell -File "$PSScriptRoot\p0_fix_ft_network.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[p0_init] init SignalBridge schema"
python -c "from sigforge.layer5_execution.bridge.store import SignalBridge; SignalBridge('data/sigforge_signals.db'); print('bridge ok')"

Write-Host "[p0_init] freqtrade-health"
sig-forge admin freqtrade-health

Write-Host "[p0_init] fill-ingest"
sig-forge admin fill-ingest

Write-Host "`nDone. Run: powershell -File scripts/p0_status.ps1"
Write-Host "Start stack:"
Write-Host "  Terminal A: sig-forge serve"
Write-Host "  Terminal B: sig-forge admin freqtrade-start --testnet"
