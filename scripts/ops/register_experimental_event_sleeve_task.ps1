# Register the daily run of the event strategy S4 on mainnet (CHG-2026-11-038). Idempotent.
# Usage (by the owner, or with the owner's authorization):
#   powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_experimental_event_sleeve_task.ps1
#
# Every day 09:15 local time (01:15 UTC, 75 minutes after the daily close the events enter and exit at;
# owner 2026-11-06: "时间可以改为09:15吗？感觉08:05 我可能没开机"):
# scripts/ops/experimental_trader.py event-sleeve --env mainnet --confirm-live. A run missed while the laptop
# sleeps starts as soon as it is available; an entry more than one day late is recorded as missed, an exit always
# runs. Any failure is a P0 e-mail and no retry; two in a row write STOP_S4.
$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Experimental-Event-Sleeve-Mainnet"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\experimental_event_sleeve_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At "09:15"

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: daily run of the event strategy S4 (mainnet); failure -> P0 e-mail, no retry" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 09:15, mainnet)"
