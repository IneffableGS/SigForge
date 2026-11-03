# Register the Binance Data Vision daily metrics / bookDepth sync (OI-36).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_binance_vision_task.ps1
#
# The task ONLY runs scripts/ops/sync_binance_vision.py (default --days 30): official
# checksummed daily files, missing days only. Research / cross-check data; nothing
# feeds a decision. Files publish about T+1..T+2.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Binance-Vision"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\binance_vision_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours(11).AddMinutes(10))

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 60) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: Binance Data Vision daily metrics / bookDepth sync (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (11:10 daily, StartWhenAvailable)"
Write-Host "  writes: data/binance_vision/{vision.db,status.json}"
