# Register the single prospective evaluation of the HAR volatility model (owner,
# 2026-10-26: "允许运行前瞻检验，并按结果推进到 paper 一级"). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_vol_paper_advance_task.ps1
#
# Daily from 2026-11-24 (cutoff 2026-10-25 + 30 days) until 2027-02-28. Each run
# executes `scripts/research/vol_model_qualify.py advance`: it waits while fewer
# than 30 post-cutoff days exist; the first run with enough days records the
# final verdict (data/models/volatility/har_rv/prospective_verdict.json) and on
# PASS promotes to paper through the canonical gate. Later runs are no-ops, so
# the evaluation happens exactly once. Nothing touches sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Vol-Paper-Advance"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\vol_paper_advance_hidden.ps1"
$Start = Get-Date "2026-11-24T10:30:00"
$End = (Get-Date "2027-02-28T23:59:59").ToString("s")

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
    -Description "SigForge OI-11: single prospective evaluation of the HAR volatility model, paper promotion on PASS" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 10:30 from 2026-11-24, until $End)"
Write-Host "  writes: data/models/volatility/har_rv/{prospective_verdict.json, advance_runs.ndjson}; data/promotion/"
