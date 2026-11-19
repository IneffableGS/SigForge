# Start `sf serve` (sigforge.cli.main serve); reuse existing listener on :8000 if already up
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$venvPy = Join-Path (Get-Location).Path ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPy) { $venvPy } else { "python" }

$listen = netstat -ano | Select-String "TCP\s+${BindHost}:${Port}\s+.*LISTENING"
if ($listen) {
    $procId = ($listen -split '\s+')[-1]
    Write-Host "Port ${BindHost}:${Port} already in use (PID $procId)."
    Write-Host "  React UI : http://${BindHost}:${Port}/ui/react/"
    Write-Host "  Legacy UI: http://${BindHost}:${Port}/ui/"
    Write-Host "Or run '.\start.ps1' from repo root to auto-pick a free port."
    exit 0
}

Write-Host "Starting sf serve:"
Write-Host "  React UI : http://${BindHost}:${Port}/ui/react/"
Write-Host "  Legacy UI: http://${BindHost}:${Port}/ui/"
& $python -m sigforge.cli.main serve --host $BindHost --port $Port
