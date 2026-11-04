# Register the daily run of the preregistered single evaluations (07 DP-1 / DP-3). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_single_evaluations_task.ps1
#
# Daily at 10:40 local until 2028-03-31 (after the amended units' deadline of 2028-01-31,
# docs/research/2026-11-04-unit-amendment-sequential-evaluation.md). Each run executes
# `scripts/research/run_single_evaluations.py`: it checks the original preregistration locks
# and the amendment lock, runs the amended evaluator and writes the first verdict that is not
# EVIDENCE MISSING / CONTINUE once to
# data/research/single_evaluations/<unit>.json; later runs never overwrite it.
# Progress and projected completion dates go to status.json / runs.ndjson. Nothing
# touches signals, sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Single-Evaluations"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\single_evaluations_hidden.ps1"
$Start = Get-Date "2026-11-04T10:40:00"
$End = (Get-Date "2028-03-31T23:59:59").ToString("s")

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $Start
$Trigger.EndBoundary = $End

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge 07 DP-1 / UNIT-AMENDMENT-2026-11-04: group-sequential evaluations of H-TAKER/H-OICONF/H-FUND-4H and H-HLPOS-24H (research data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 10:40 from 2026-11-04, until $End)"
Write-Host "  writes: data/research/single_evaluations/{<unit>.json, status.json, runs.ndjson}"
