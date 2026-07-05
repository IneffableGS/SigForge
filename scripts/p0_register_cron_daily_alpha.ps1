# Idempotent: register SigForge-P0-DailyAlpha (daily 08:00 local)
# Usage: powershell -ExecutionPolicy Bypass -File scripts/p0_register_cron_daily_alpha.ps1

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-P0-DailyAlpha"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
$LaunchVbs = Join-Path $PSScriptRoot "_sigforge_launch.vbs"

$ActionArgs = "//Nologo `"$LaunchVbs`" admin daily-alpha"
$Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument $ActionArgs -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Daily -At "08:00"

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description "SigForge P0: daily alpha-report + JSON snapshot" | Out-Null

Write-Host "Registered scheduled task: $TaskName"
Write-Host "  Launcher: $LaunchVbs admin daily-alpha"
Write-Host "  Schedule: daily at 08:00"
