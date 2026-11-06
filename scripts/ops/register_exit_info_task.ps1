# Register the daily H-EXITINFO-1 aggregates (CHG-2026-11-052; data only). Idempotent. Daily 09:30 local (after the
# UTC day closes). Usage: powershell -ExecutionPolicy Bypass -File D:\SigForge\scripts\ops\register_exit_info_task.ps1
$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Exit-Info-Daily"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\aggregate_exit_info_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At "09:30"

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: daily H-EXITINFO-1 aggregates (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 09:30)"
