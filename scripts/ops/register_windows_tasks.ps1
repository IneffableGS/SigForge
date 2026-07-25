# Native Soak Auto Ops — register Windows Scheduled Tasks (ops only).
# Run once (Admin recommended):
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_windows_tasks.ps1
#
# Hardening (2026-07-25):
# - Hidden / NonInteractive powershell
# - WakeToRun + StartWhenAvailable (catch sleep miss)
# - Restart on failure (3x / 5min)
# - Daily miss-report watchdog at 10:15
#
# Strongly recommended during 14d Soak: AC power, disable sleep / Modern Standby.

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Py) { throw "python not found on PATH" }

$DailyScript = Join-Path $Root "scripts\ops\run_daily.ps1"
$DrillScript = Join-Path $Root "scripts\ops\run_restart_drill.ps1"
$WatchdogScript = Join-Path $Root "scripts\ops\run_daily_watchdog.ps1"

$PsArgs = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File"

function New-SoakSettings {
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -WakeToRun `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 5) `
        -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
        -MultipleInstances IgnoreNew
    return $settings
}

function Register-SoakTask {
    param(
        [string]$Name,
        [string]$ScriptPath,
        [datetime]$At,
        [string]$Description,
        [ValidateSet("Daily", "Once")]
        [string]$TriggerKind = "Daily"
    )
    $action = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "$PsArgs `"$ScriptPath`"" `
        -WorkingDirectory $Root
    if ($TriggerKind -eq "Daily") {
        $trigger = New-ScheduledTaskTrigger -Daily -At $At
    } else {
        $trigger = New-ScheduledTaskTrigger -Once -At $At
    }
    $settings = New-SoakSettings
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger `
        -Settings $settings -Description $Description | Out-Null
    Write-Host "Registered: $Name @ $At ($TriggerKind)"
}

# Daily 09:30 Asia/Shanghai ≈ local machine clock (set PC timezone to China Standard Time)
Register-SoakTask -Name "SigForge-NativeSoak-Daily" -ScriptPath $DailyScript `
    -At ([datetime]"09:30") -Description "Native Soak daily recovery + report + notify" `
    -TriggerKind Daily

# Miss-report watchdog: if 09:30 was skipped (sleep), force re-run + notify
Register-SoakTask -Name "SigForge-NativeSoak-DailyWatchdog" -ScriptPath $WatchdogScript `
    -At ([datetime]"10:15") -Description "Native Soak daily miss-report watchdog" `
    -TriggerKind Daily

# Restart drills (09:45 — after daily check)
$drills = @(
    @{ Name = "SigForge-NativeSoak-Drill-Day3"; Date = "2026-07-25 09:45" },
    @{ Name = "SigForge-NativeSoak-Drill-Day7"; Date = "2026-07-29 09:45" },
    @{ Name = "SigForge-NativeSoak-Drill-Day12"; Date = "2026-08-03 09:45" }
)
foreach ($d in $drills) {
    Register-SoakTask -Name $d.Name -ScriptPath $DrillScript `
        -At ([datetime]$d.Date) -Description "Native Soak Restart Drill" `
        -TriggerKind Once
}

# Best-effort: enable Task Scheduler operational history (may need Admin)
try {
    wevtutil sl Microsoft-Windows-TaskScheduler/Operational /e:true 2>$null | Out-Null
    Write-Host "Task Scheduler Operational log: enabled (or already on)"
} catch {
    Write-Host "WARN: could not enable Task Scheduler history (run as Admin once)"
}

Write-Host ""
Write-Host "Done. Verify: Get-ScheduledTask -TaskName 'SigForge-NativeSoak*'"
Write-Host "Manual dry-run: powershell -File scripts\ops\run_daily.ps1"
Write-Host "IMPORTANT: keep PC awake on AC during Soak, or watchdog at 10:15 will catch misses."
