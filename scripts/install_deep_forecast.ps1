# Install PyTorch + TimesFM + ML artifacts stack for Kronos/TimesFM L2 models
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "Installing deep-forecast extras (torch, timesfm, lightgbm)..."
& .\.venv\Scripts\python.exe -m pip install -e ".[forecast,timesfm,prediction,memory]"

Write-Host ""
Write-Host "Verify L2 registry:"
& .\.venv\Scripts\sig-forge.exe admin doctor --model-health

Write-Host ""
Write-Host "Optional: runtime probe (loads Kronos/TimesFM weights, may take minutes):"
Write-Host "  sig-forge admin doctor --model-health-runtime"

Write-Host ""
Write-Host "Train ML direction models before live_credible:"
Write-Host "  sig-forge forecast-train BTC/USDT --all-horizons"
Write-Host "  sig-forge forecast-train ETH/USDT --all-horizons"
