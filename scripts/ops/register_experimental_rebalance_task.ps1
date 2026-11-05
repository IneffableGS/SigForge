# Register the unattended weekly rebalance of the experimental trader on the demo venue
# (HG-EXEC-INFRA-1105 decision 4, inside EXPERIMENTAL-LIVE-2026-11-04). Idempotent.
# Usage (by the owner): powershell -ExecutionPolicy Bypass -File scripts/ops/register_experimental_rebalance_task.ps1
#
# Every Monday 08:45 local time (after SigForge-Crypto-Index 08:10 and SigForge-Paper-LowVol 08:30):
# scripts/ops/experimental_trader.py unattended-rebalance --env demo. Demo only; any failure is a P0
# e-mail and no retry. A run missed while the laptop sleeps starts as soon as it is available (the
# always-on host stays shelved, decision 2); it wakes the computer like SigForge-Experimental-Monitor.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Experimental-Rebalance-Demo"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\experimental_rebalance_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At "08:45"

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
    -Description "SigForge HG-EXEC-INFRA-1105: unattended weekly rebalance of the experimental trader, demo only (failure -> P0 e-mail, no retry)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (Mondays 08:45, demo only)"
