# Register daily Crypto Top 20 1m kline sync up to yesterday UTC into minute_klines.db.
# Idempotent: re-running replaces the named task cleanly.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_minute_klines_task.ps1

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Minute-Klines-Daily"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\minute_klines_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours(11).AddMinutes(25))

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 90) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: Crypto Top 20 1m klines sync up to yesterday UTC (data/research/studies/minute_klines.db)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (11:25 daily, StartWhenAvailable)"
Write-Host "  writes: data/research/studies/{minute_klines.db,minute_klines_status.json}"
