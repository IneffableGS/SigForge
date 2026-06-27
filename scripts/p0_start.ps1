# Start P0 stack (SigForge serve + Freqtrade testnet) — two new windows
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "Running p0_init..."
powershell -File "$PSScriptRoot\p0_init.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$root = (Get-Location).Path
$ftCmd = (sig-forge admin freqtrade-start --testnet | Select-Object -Skip 1) -join " "

Write-Host "Starting SigForge serve in new window..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; sig-forge serve --host 127.0.0.1 --port 8000"

Start-Sleep -Seconds 2

Write-Host "Starting Freqtrade testnet in new window..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; $ftCmd"

Write-Host "`nP0 stack starting. Verify:"
Write-Host "  curl http://127.0.0.1:8000/health"
Write-Host "  sig-forge admin freqtrade-health"
Write-Host "  powershell -File scripts/p0_status.ps1"
