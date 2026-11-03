# Register the Binance delisting / new-listing announcement poll (OI-36).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_binance_announcements_task.ps1
#
# The task ONLY runs scripts/ops/sync_binance_announcements.py: public CMS catalogs
# 161 (Delisting) and 48 (New Cryptocurrency Listing). A risk-event record; nothing
# feeds a decision.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Binance-Announcements"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\binance_announcements_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Once -At ([datetime]::Now.AddMinutes(2)) `
    -RepetitionInterval (New-TimeSpan -Minutes 30)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: Binance delisting / new-listing announcement poll (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every 30 minutes, StartWhenAvailable)"
Write-Host "  writes: data/announcements/{binance.db,status.json}"
