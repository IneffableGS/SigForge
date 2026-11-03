# Start `sf serve` (sigforge.cli.main serve); reuse existing listener on :8000 if already up
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$listen = netstat -ano | Select-String "TCP\s+${BindHost}:${Port}\s+.*LISTENING"
if ($listen) {
    $procId = ($listen -split '\s+')[-1]
    Write-Host "Port ${BindHost}:${Port} already in use (PID $procId). SigForge serve likely running."
    Write-Host "  UI: http://${BindHost}:${Port}/ui/"
    Write-Host "To restart: Stop-Process -Id $procId -Force; sf serve --host $BindHost --port $Port"
    exit 0
}

Write-Host "Starting sf serve on http://${BindHost}:${Port}/ui/"
python -m sigforge.cli.main serve --host $BindHost --port $Port
