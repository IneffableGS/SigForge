# Register the account event stream (成交事件流; HG-EXEC-INFRA-1105 step 1a). Idempotent.
# Usage (by the owner):
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_account_event_stream_task.ps1            # demo
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_account_event_stream_task.ps1 -Environment mainnet
#
# Read-only: no order, position or balance call; the only non-GET calls are the listen-key session.
# Supervision (the pattern of the retired SigForge-Market-Streams): at logon and every 5 minutes; the process holds a
# single-instance lock, so a start while it is alive exits at once, and after the laptop slept the
# next trigger restarts it and the first session backfills the gap from REST.
param([ValidateSet("demo", "mainnet")][string]$Environment = "demo")

$ErrorActionPreference = "Stop"
$TaskName = if ($Environment -eq "mainnet") { "SigForge-Account-Events-Mainnet" } else { "SigForge-Account-Events-Demo" }
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\account_event_stream_hidden.ps1"

$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Environment {1}' -f $Launcher, $Environment) `
    -WorkingDirectory $RepoRoot

$Repeat = New-ScheduledTaskTrigger -Once -At ([datetime]::Now.AddMinutes(1)) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)
$AtLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew `
    -Priority 4 `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($Repeat, $AtLogon) -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge HG-EXEC-INFRA-1105 1a: read-only account event stream ($Environment), single instance" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (at logon + every 5 minutes, single instance)"
Write-Host "  writes: data/account_events/$Environment/{account_events.db, status.json}"
