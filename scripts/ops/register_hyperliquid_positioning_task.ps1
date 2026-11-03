# Register the hourly Hyperliquid wallet positioning snapshot (HG-BORROW-1025 item 3).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_hyperliquid_positioning_task.ps1
#
# The task ONLY runs scripts/ops/snapshot_hyperliquid_positioning.py: public
# Hyperliquid leaderboard (cohorts re-selected daily) + clearinghouseState of
# each member, written to data/hyperliquid/. Data only; nothing feeds a decision.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Hyperliquid-Positioning"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\snapshot_hyperliquid_positioning_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Once -At ([datetime]::Now.AddMinutes(2)) `
    -RepetitionInterval (New-TimeSpan -Minutes 60)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: Hyperliquid whale / smart-money positioning snapshot (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every hour)"
Write-Host "  writes: data/hyperliquid/positioning.db, data/hyperliquid/runs.ndjson"
