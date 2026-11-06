# Register the SigForge daily report (HG-NOTIFY-DIGEST-1104; owner 2026-11-04: 09:00, once a day).
# Idempotent. Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_daily_report_task.ps1
#
# Daily at 09:00 local (Beijing time). Each run executes scripts/ops/send_daily_report.py: a
# read-only summary of the files the system writes plus the paper account, e-mailed once per day
# through the notification dispatcher. Nothing touches signals, sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Daily-Report"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\daily_report_hidden.ps1"
$Start = Get-Date "2026-11-05T09:00:00"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $Start

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge HG-NOTIFY-DIGEST-1104: daily report e-mail at 09:00 (read-only summary)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 09:00 local from 2026-11-05)"
