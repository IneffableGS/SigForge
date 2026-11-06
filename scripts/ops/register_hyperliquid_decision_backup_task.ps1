# Register the H-HLPOS decision-window backup snapshot (HG-FIX-1026E, D4).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_hyperliquid_decision_backup_task.ps1
#
# Daily at 01:50, 02:20 and 02:45 UTC it runs snapshot_hyperliquid_positioning.py
# --decision-backup, which snapshots only if today's [00:00, 03:00) UTC window has no
# snapshot yet (the hourly :39 run missed it). A late start outside the window does nothing.
# 2026-11-03 (07 DP-1 finding): the host sat in Modern Standby across 00:39 and 00:50 UTC
# every morning since the H-HLPOS freeze, so no decision snapshot was ever taken; the task
# now asks Windows to wake the computer (WakeToRun) and tries three times in the window.
# 2026-11-06: UNIT-AMENDMENT-2026-11-04 widened the window to [00:00, 03:00) UTC (08:00-11:00 local),
# so the tries moved to 01:50 / 02:20 / 02:45 UTC, after the hourly :39 runs and inside the window.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Hyperliquid-Decision-Backup"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\snapshot_hyperliquid_positioning_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" --decision-backup' -f $Launcher) `
    -WorkingDirectory $RepoRoot

# 01:50 / 02:20 / 02:45 UTC expressed in the host's local time zone
$Trigger = @(110, 140, 165) | ForEach-Object {
    New-ScheduledTaskTrigger -Daily -At ([datetime]::UtcNow.Date.AddMinutes($_).ToLocalTime())
}

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: H-HLPOS decision-window backup snapshot (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 01:50 / 02:20 / 02:45 UTC, wakes the computer)"
Write-Host "  writes: data/hyperliquid/positioning.db, data/hyperliquid/runs.ndjson"
