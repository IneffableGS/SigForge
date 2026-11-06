# Register the daily research universe data refresh (HG-UNIVERSE-DISCOVERY-1105, CHG-2026-11-023). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_research_universe_task.ps1
#
# Daily at 08:40 local (00:40 UTC). Each run executes scripts/ops/research_universe_hidden.ps1:
# perpetual daily bars and the research universe contract, the members' funding and daily metrics
# (Binance Data Vision and public REST market data, resumable), then the research factor panels.
# The weekly discovery (register_weekly_discovery_task.ps1) refuses to run on panels older than 36 h.
# Research data only: nothing touches signals, sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Research-Universe"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\research_universe_hidden.ps1"
$Start = Get-Date "2026-11-06T08:40:00"

# conhost --headless gives powershell.exe no visible console; powershell.exe must stay the
# first argument after --headless (0x80070002 otherwise).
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
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge CHG-2026-11-023: daily research universe (crypto 100) bars, derivatives and factor panels (research data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 08:40 local from 2026-11-06)"
Write-Host "  writes: data/universe/binance_perp_index100_v1.json, data/research/universe100/{perp_daily.db, derivatives.db, factor_panel_u100_*.db, *.json}"
