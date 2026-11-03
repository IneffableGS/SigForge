# Testnet stack one-time / daily init — bridge, FT keys, health
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "[testnet_stack_init] fix FT network (aiodns + ccxt testnet config)"
powershell -File "$PSScriptRoot\freqtrade_fix_network.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[testnet_stack_init] init SignalBridge schema"
python -c "from sigforge.layer5_execution.bridge.store import SignalBridge; SignalBridge('data/sigforge_signals.db'); print('bridge ok')"

Write-Host "[testnet_stack_init] freqtrade-health"
python -m sigforge.cli.main admin freqtrade-health

Write-Host "[testnet_stack_init] fill-ingest"
python -m sigforge.cli.main admin fill-ingest

Write-Host "`nDone. Run: powershell -File scripts/testnet_stack_status.ps1"
Write-Host "Start stack:"
Write-Host "  Terminal A: sf serve"
Write-Host "  Terminal B: sf admin freqtrade-start --testnet"
