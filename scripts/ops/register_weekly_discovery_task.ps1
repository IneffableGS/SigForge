# Register the weekly automated discovery (HG-UNIVERSE-DISCOVERY-1105, CHG-2026-11-023). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_weekly_discovery_task.ps1
#
# Sundays at 10:00 local (02:00 UTC), after the daily SigForge-Research-Universe refresh. Each run screens
# the factor library entries not yet screened in the current data quarter (every screen is a counted trial
# in data/research/discovery/exploration_ledger.jsonl) and lists those passing the fixed rule as
# candidates for preregistration (data/research/discovery/candidates.json). Preregistration stays the
# owner's decision. Exploratory research only: nothing touches signals, sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Weekly-Discovery"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\weekly_discovery_hidden.ps1"
$Start = Get-Date "2026-11-08T10:00:00"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $Start

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge CHG-2026-11-023: weekly automated discovery on the research universe (exploratory research only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (Sundays 10:00 local from 2026-11-08)"
Write-Host "  writes: data/research/discovery/{auto/*.json, candidates.json, weekly_status.json}, appends exploration_ledger.jsonl"
