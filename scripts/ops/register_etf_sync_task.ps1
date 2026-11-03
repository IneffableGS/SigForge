# Register the twice-daily Farside ETF flow sync (OI-30).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_etf_sync_task.ps1
#
# The task ONLY runs `sf admin etf-sync-farside`, which writes
# data/etf_flow/{btc,eth,sol,hype}.json (last good file kept on failure).
# Farside publishes after the US close; data older than
# data_providers.etf_flow.max_age_days is reported stale by the ETF source.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-ETF-Sync"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\etf_sync_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
foreach ($Hour in @(9, 21)) {
    $Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($Hour).AddMinutes(40))
}

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: Farside ETF daily flow sync (BTC / ETH / SOL / HYPE)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (09:40 / 21:40 daily, StartWhenAvailable)"
Write-Host "  writes: data/etf_flow/{btc,eth,sol,hype}.json"
