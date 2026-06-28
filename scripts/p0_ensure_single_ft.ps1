# Ensure exactly one Freqtrade testnet stack (p0_ft_trade.py).
# Usage:
#   powershell -File scripts/p0_ensure_single_ft.ps1          # report only
#   powershell -File scripts/p0_ensure_single_ft.ps1 -Fix    # stop duplicates

param(
    [switch]$Fix
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

function Get-P0FtProcesses {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'p0_ft_trade\.py' -or ($_.CommandLine -match 'freqtrade' -and $_.CommandLine -notmatch 'p0_ft_trade') }
}

function Get-StandaloneFreqtrade {
    Get-CimInstance Win32_Process -Filter "Name = 'freqtrade.exe'" -ErrorAction SilentlyContinue
}

$ftWrappers = @(Get-P0FtProcesses | Where-Object { $_.CommandLine -match 'p0_ft_trade\.py' })
$standalone = @(Get-StandaloneFreqtrade)
$orphanFtPy = @(Get-P0FtProcesses | Where-Object { $_.CommandLine -match 'freqtrade' -and $_.CommandLine -notmatch 'p0_ft_trade' })

Write-Host "=== P0 FT instance check ===" -ForegroundColor Cyan
Write-Host ("  p0_ft_trade.py: {0}" -f $ftWrappers.Count)
foreach ($p in $ftWrappers) {
    Write-Host ("    PID {0}" -f $p.ProcessId)
}
Write-Host ("  standalone freqtrade.exe: {0}" -f $standalone.Count)
Write-Host ("  orphan python+freqtrade: {0}" -f $orphanFtPy.Count)

$heartbeatPid = $null
$hbPath = "data/freqtrade_heartbeat.json"
if (Test-Path $hbPath) {
    try {
        $hb = Get-Content $hbPath -Raw | ConvertFrom-Json
        $heartbeatPid = [int]$hb.pid
        $ts = [datetimeoffset]::Parse($hb.timestamp)
        $age = ([datetimeoffset]::UtcNow - $ts).TotalSeconds
        Write-Host ("  heartbeat pid={0} age={1:N0}s source={2}" -f $hb.pid, $age, $hb.source)
    } catch {
        Write-Host "  heartbeat: parse error"
    }
}

$ok = ($ftWrappers.Count -eq 1) -and ($standalone.Count -eq 0) -and ($orphanFtPy.Count -eq 0)
if ($heartbeatPid -and $ftWrappers.Count -eq 1 -and $ftWrappers[0].ProcessId -ne $heartbeatPid) {
    Write-Host "  WARN: heartbeat PID != sole p0_ft_trade PID" -ForegroundColor Yellow
}

if ($ok) {
    Write-Host "OK: single FT stack" -ForegroundColor Green
    exit 0
}

if (-not $Fix) {
    Write-Host "FAIL: expected 1 p0_ft_trade, 0 standalone freqtrade.exe" -ForegroundColor Red
    Write-Host "  Run: powershell -File scripts/p0_ensure_single_ft.ps1 -Fix"
    exit 1
}

$keepPid = $null
if ($heartbeatPid -and ($ftWrappers | Where-Object { $_.ProcessId -eq $heartbeatPid })) {
    $keepPid = $heartbeatPid
} elseif ($ftWrappers.Count -ge 1) {
    $keepPid = ($ftWrappers | Sort-Object CreationDate -Descending | Select-Object -First 1).ProcessId
}

$toStop = @()
foreach ($p in $ftWrappers) {
    if ($p.ProcessId -ne $keepPid) { $toStop += $p.ProcessId }
}
foreach ($p in $standalone) { $toStop += $p.ProcessId }
foreach ($p in $orphanFtPy) { $toStop += $p.ProcessId }

foreach ($pid in ($toStop | Select-Object -Unique)) {
    Write-Host "Stopping PID $pid..."
    Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue
}

Start-Sleep -Seconds 2
$ftWrappers = @(Get-P0FtProcesses | Where-Object { $_.CommandLine -match 'p0_ft_trade\.py' })
$standalone = @(Get-StandaloneFreqtrade)
if ($ftWrappers.Count -eq 1 -and $standalone.Count -eq 0) {
    Write-Host "OK: fixed to single FT (PID $($ftWrappers[0].ProcessId))" -ForegroundColor Green
    exit 0
}

Write-Host "FAIL: still not single FT — start manually:" -ForegroundColor Red
Write-Host "  sig-forge admin freqtrade-start --testnet"
exit 1
