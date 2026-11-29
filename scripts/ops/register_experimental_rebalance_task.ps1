# Register the unattended weekly rebalance of the experimental trader. Idempotent.
# Usage (by the owner):
#   powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_experimental_rebalance_task.ps1                         # demo
#   powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_experimental_rebalance_task.ps1 -Environment mainnet    # mainnet
#
# Every Monday 09:15 local time (UTC+8, owner 2026-11-29; shares trade_lock safely with 09:15 S4 daily task):
# scripts/ops/experimental_trader.py unattended-rebalance. demo: HG-EXEC-INFRA-1105 decision 4; mainnet:
# HG-UNATTENDED-1105 (refused by the trader until the owner's first attended mainnet rebalance). Any failure
# is a P0 e-mail and no retry; two in a row switch unattended runs off (STOP_UNATTENDED). A run missed
# while the laptop sleeps starts as soon as it is available; it wakes the computer like the monitor.
param([ValidateSet("demo", "mainnet")][string]$Environment = "demo")

$ErrorActionPreference = "Stop"
$TaskName = if ($Environment -eq "mainnet") { "SigForge-Experimental-Rebalance-Mainnet" } else { "SigForge-Experimental-Rebalance-Demo" }
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\experimental_rebalance_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Environment {1}' -f $Launcher, $Environment) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At "09:15"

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
    -Description "SigForge: unattended weekly rebalance of the experimental trader ($Environment); failure -> P0 e-mail, no retry" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (Mondays 09:15, $Environment)"
