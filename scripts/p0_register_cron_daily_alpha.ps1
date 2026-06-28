# Idempotent: register SigForge-P0-DailyAlpha (daily 08:00 local)
# Usage: powershell -ExecutionPolicy Bypass -File scripts/p0_register_cron_daily_alpha.ps1

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-P0-DailyAlpha"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ScriptPath = Join-Path $PSScriptRoot "p0_daily_alpha.ps1"

$ActionArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $ActionArgs -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Daily -At "08:00"

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description "SigForge P0: daily alpha-report + JSON snapshot" | Out-Null

Write-Host "Registered scheduled task: $TaskName"
Write-Host "  Script: $ScriptPath"
Write-Host "  Schedule: daily at 08:00"
