# Register the H-LOWVOL-1W paper book (route A, paper; owner 2026-11-04). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_paper_low_vol_task.ps1
#
# Daily at 08:30 local (00:30 UTC): after the crypto index refresh (08:10) and before the daily
# report (09:00). Each run executes scripts/ops/paper_low_vol.py: settles paper orders, re-forms
# the book on Mondays and marks it. Paper evidence only; nothing reaches a venue.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Paper-LowVol"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\paper_low_vol_hidden.ps1"
$Start = Get-Date "2026-11-05T08:30:00"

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
    -Description "SigForge route A (owner 2026-11-04): H-LOWVOL-1W book on the paper account, daily 08:30 (paper evidence only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 08:30 local from 2026-11-05)"
