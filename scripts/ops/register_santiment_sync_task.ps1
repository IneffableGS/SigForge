# Register the daily Santiment metric sync (OI-35).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_santiment_sync_task.ps1
#
# The task ONLY runs `sf admin santiment-sync`, which writes
# data/santiment/{slug}/{metric}.json (last good file kept on failure).
# The free plan serves data 30 days late; such files are marked restricted and
# are not used as a primary source (max_lag_days_for_primary).

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Santiment-Sync"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\santiment_sync_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours(8).AddMinutes(30))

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
    -Description "SigForge: Santiment daily metric sync (BTC / ETH / SOL)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (08:30 daily, StartWhenAvailable)"
Write-Host "  writes: data/santiment/{slug}/{metric}.json"
