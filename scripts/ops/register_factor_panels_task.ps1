# Register the universe v2 factor panel accumulation (4h, 1h, 1d), twice a day.
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_factor_panels_task.ps1
#
# The task ONLY runs scripts/ops/accumulate_factor_panels.py, which writes
# data/panels_v2/ (OHLCV store, three factor panels, status and run log).
# Each run fetches only the bars missing since the newest stored one, so a run
# caught up after the host was off (StartWhenAvailable) closes the gap.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Factor-Panels-V2"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\accumulate_factor_panels_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
foreach ($Hour in @(0, 12)) {
    $Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($Hour).AddMinutes(50))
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
    -Description "SigForge: universe v2 factor panels (4h / 1h / 1d) backfill + accumulation" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (00:50 / 12:50 daily, StartWhenAvailable)"
Write-Host "  writes: data/panels_v2/"
