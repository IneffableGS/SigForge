# Idempotent: register SigForge-P0-FillIngest (every 10 minutes)
# Usage: powershell -ExecutionPolicy Bypass -File scripts/p0_register_cron_fill_ingest.ps1

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-P0-FillIngest"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
$LaunchVbs = Join-Path $PSScriptRoot "_sigforge_launch.vbs"

$ActionArgs = "//Nologo `"$LaunchVbs`" admin fill-ingest"
$Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument $ActionArgs -WorkingDirectory $RepoRoot

# Repeat every 10 minutes indefinitely (start slightly in the past so first run is soon)
$StartAt = (Get-Date).AddMinutes(-1)
$Trigger = New-ScheduledTaskTrigger -Once -At $StartAt -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 3650)

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description "SigForge P0: fill-ingest every 10 minutes" | Out-Null

Write-Host "Registered scheduled task: $TaskName"
Write-Host "  Launcher: $LaunchVbs admin fill-ingest"
Write-Host "  WorkingDirectory: $RepoRoot"
Write-Host "  Schedule: every 10 minutes"

