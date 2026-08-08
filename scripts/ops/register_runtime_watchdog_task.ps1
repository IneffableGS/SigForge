param(
    [string]$TaskName = "SigForge-Runtime-Watchdog",
    [string]$DataDir = "data/soak_testnet_v2",
    [int]$IntervalMinutes = 1,
    [switch]$WhatIf,
    [switch]$Unregister,
    [switch]$Verify
)

# WP-08E: supervise the WP-05 runtime watchdog via Windows Task Scheduler.
#
# The watchdog itself stays OBSERVE -> DETECT -> ALERT only (no execution
# authority). This task is its supervisor: 1-minute trigger + StartWhenAvailable
# (catch sleep misses) + failure restart (3x / 1min). A daily ops task remains
# the second-layer fallback that verifies this task still exists.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_runtime_watchdog_task.ps1          # register
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_runtime_watchdog_task.ps1 -WhatIf   # dry-run
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_runtime_watchdog_task.ps1 -Verify   # read-only status
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_runtime_watchdog_task.ps1 -Unregister

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$WatchdogScript = Join-Path $Root "scripts\ops\watchdog.py"
$Heartbeat = Join-Path $Root (Join-Path $DataDir "health\sigforge_heartbeat.json")
$State = Join-Path $Root (Join-Path $DataDir "health\watchdog_state.json")

if (-not (Test-Path $Python)) {
    throw "venv python not found: $Python"
}
if (-not (Test-Path $WatchdogScript)) {
    throw "watchdog script not found: $WatchdogScript"
}

$WatchdogArgs = @(
    $WatchdogScript,
    "--once",
    "--heartbeat", $Heartbeat,
    "--state", $State
)

if ($Verify) {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-Host "Task: $TaskName NOT REGISTERED"
        exit 1
    }
    $info = Get-ScheduledTaskInfo -TaskName $TaskName
    Write-Host "Task: $TaskName"
    Write-Host "  State        : $($task.State)"
    Write-Host "  LastRunTime  : $($info.LastRunTime)"
    Write-Host "  LastTaskResult: $($info.LastTaskResult)"
    Write-Host "  NextRunTime  : $($info.NextRunTime)"
    Write-Host "  Heartbeat    : $Heartbeat"
    exit 0
}

if ($Unregister) {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-Host "Task: $TaskName NOT REGISTERED (nothing to unregister)."
        exit 0
    }
    if ($WhatIf) {
        Write-Host "[DRY-RUN] would unregister task: $TaskName"
        exit 0
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Unregistered: $TaskName"
    exit 0
}

$action = New-ScheduledTaskAction -Execute $Python `
    -Argument ($WatchdogArgs -join " ") `
    -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
    -RepetitionDuration (New-TimeSpan -Days 999)
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
    -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U

if ($WhatIf) {
    Write-Host "[DRY-RUN] would register task: $TaskName"
    Write-Host "[DRY-RUN]   execute : $Python"
    Write-Host "[DRY-RUN]   args    : $($WatchdogArgs -join ' ')"
    Write-Host "[DRY-RUN]   trigger : every ${IntervalMinutes} min (once, repetition)"
    Write-Host "[DRY-RUN]   settings: StartWhenAvailable + RestartCount=3/1min + IgnoreNew"
    Write-Host "[DRY-RUN]   principal: $env:USERNAME (S4U, login-independent)"
    exit 0
}

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal `
    -Description "SigForge runtime watchdog supervisor (WP-08E): observe/detect/alert only" | Out-Null
Write-Host "Registered: $TaskName (every ${IntervalMinutes} min, StartWhenAvailable)"
Write-Host "  heartbeat: $Heartbeat"
Write-Host "  state    : $State"
