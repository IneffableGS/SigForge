# Register the daily scoring of matured online forecasts (HG-FIX-1026E, D5).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_forecast_eval_task.ps1
#
# The task ONLY runs `sf admin forecast-eval --json`: forecasts whose horizon has
# ended are scored at the bar that closed then (data/sigforge_forecasts.db,
# evaluation ledger). Records without a timeframe stay pending. Auto-retrain
# follows forecast.prediction.auto_retrain_after_eval (false).

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Forecast-Eval"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\forecast_eval_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours(7).AddMinutes(30))

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: score matured online forecasts (evaluation data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (07:30 daily, StartWhenAvailable)"
Write-Host "  writes: data/sigforge_forecasts.db outcomes, evaluation ledger"
