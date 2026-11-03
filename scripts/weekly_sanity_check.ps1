# Weekly execution + forecast sanity check
# Usage: powershell -File scripts/weekly_sanity_check.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$stamp = Get-Date -Format "yyyy-MM-dd"
$outDir = "data/ops"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

Write-Host "[weekly] execution-gap"
python -m sigforge.cli.main admin execution-gap | Tee-Object -FilePath "$outDir/execution-gap-$stamp.txt"

Write-Host "[weekly] freqtrade-health"
python -m sigforge.cli.main admin freqtrade-health | Tee-Object -FilePath "$outDir/freqtrade-health-$stamp.txt"

Write-Host "[weekly] forecast-walkforward BTC/USDT"
python -m sigforge.cli.main forecast-walkforward BTC/USDT | Tee-Object -FilePath "$outDir/walkforward-btc-$stamp.txt"

Write-Host "done."
