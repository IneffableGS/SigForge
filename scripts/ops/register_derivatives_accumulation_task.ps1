# Register the daily accumulation of perishable Binance futures series.
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_derivatives_accumulation_task.ps1
#
# The task ONLY runs scripts/ops/accumulate_derivatives.py, which writes
# data/derivatives_history.db plus its status/ndjson artifacts. No research,
# claim, decision or execution command is run.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Derivatives-Accumulate"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\accumulate_derivatives_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

# Twice a day. Binance keeps these series ~30 days, so any single run (or a
# run caught up after the host slept, via StartWhenAvailable) closes the gap.
$Triggers = @()
foreach ($Hour in @(9, 21)) {
    $Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($Hour).AddMinutes(20))
}

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge P0: daily accumulation of Binance OI / taker ratio / long-short ratio (5m, ~30-day retention) and funding rates" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (09:20 / 21:20 daily, StartWhenAvailable)"
Write-Host "  writes: data/derivatives_history.db, data/derivatives_accumulation_status.json, data/derivatives_accumulation.ndjson"
