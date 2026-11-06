# Register the 5-minute mainnet monitor of the experimental trader (HG-UNATTENDED-1105 decision 3). Idempotent.
# Usage (by the owner): powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_experimental_mainnet_monitor_task.ps1
#
# Every 5 minutes: scripts/ops/experimental_trader.py monitor --env mainnet --confirm-live (status, and on the
# 30 USDT cumulative stop a reduce-only flatten, STOP and a P0 e-mail). SigForge-Experimental-Monitor keeps
# watching demo (and mainnet) every 15 minutes; the monitor holds a per-environment lock, so overlapping runs
# never flatten twice. It never opens or increases a position.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Experimental-Monitor-Mainnet"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\experimental_monitor_mainnet_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 4) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge HG-UNATTENDED-1105: experimental trader mainnet monitor every 5 minutes (stop -> reduce-only flatten + P0 e-mail)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every 5 minutes)"
