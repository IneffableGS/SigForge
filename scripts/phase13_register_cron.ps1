# EP1 Phase 13: register the OOS data accumulation scheduled task.
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/phase13_register_cron.ps1
#
# The registered task ONLY runs scripts/phase13_accumulate.py (closed-bar
# backfill -> factor panel -> read-only integrity/readiness). It never runs
# any measurement, cycle or claim command and never writes canonical state.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Phase13-Accumulate"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# Resolve the project pythonw.exe (writes scripts/.pythonw_path, gitignored).
& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
$Pythonw = (Get-Content (Join-Path $PSScriptRoot ".pythonw_path") -Raw).Trim()
if (-not (Test-Path $Pythonw)) {
    throw "pythonw not found: $Pythonw (re-run scripts\_ensure_pythonw_path.ps1)"
}

$ScriptPath = Join-Path $RepoRoot "scripts\phase13_accumulate.py"
$LogPath = Join-Path $RepoRoot "data\phase13_accumulation.ndjson"

$Action = New-ScheduledTaskAction `
    -Execute $Pythonw `
    -Argument ('"{0}"' -f $ScriptPath) `
    -WorkingDirectory $RepoRoot

# Six runs/day, ~15 minutes after each 4h bar closes (00/04/08/12/16/20 UTC;
# identical set in local Asia/Shanghai because +8h is a cyclic shift).
$Triggers = @()
foreach ($Hour in @(0, 4, 8, 12, 16, 20)) {
    $At = [datetime]::Today.AddHours($Hour).AddMinutes(15)
    $Triggers += New-ScheduledTaskTrigger -Daily -At $At
}

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5) `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal `
    -UserId $env:USERNAME `
    -LogonType Interactive `
    -RunLevel Limited

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Triggers `
    -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge EP1 Phase 13: incremental Binance 4h backfill + factor panel + read-only OOS readiness (no research decisions, no canonical writes)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName"
Write-Host "  pythonw : $Pythonw"
Write-Host "  script  : $ScriptPath"
Write-Host "  triggers: 00:15 / 04:15 / 08:15 / 12:15 / 16:15 / 20:15"
Write-Host "  ndjson  : $LogPath"
