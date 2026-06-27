# Start sig-forge serve; reuse existing listener on :8000 if already up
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
    Write-Host "To restart: Stop-Process -Id $procId -Force; sig-forge serve --host $BindHost --port $Port"
    exit 0
}

Write-Host "Starting sig-forge serve on http://${BindHost}:${Port}/ui/"
sig-forge serve --host $BindHost --port $Port
