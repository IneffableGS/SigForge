# Register the experimental trader monitor (EXPERIMENTAL-LIVE-2026-11-04). Idempotent.
# Usage (by the owner): powershell -ExecutionPolicy Bypass -File scripts/ops/register_experimental_monitor_task.ps1
#
# Every 15 minutes: scripts/ops/experimental_trader.py monitor (demo; mainnet once it has orders).
# On the 30 USDT cumulative stop it flattens the trader's own positions (reduce-only), writes STOP
# and sends a P0 e-mail. It never opens or increases a position.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Experimental-Monitor"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\experimental_monitor_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)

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
    -Description "SigForge EXPERIMENTAL-LIVE-2026-11-04: experimental trader monitor every 15 minutes (stop -> reduce-only flatten + P0 e-mail)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every 15 minutes)"
