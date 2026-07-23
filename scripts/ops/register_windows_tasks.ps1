# Native Soak Auto Ops — register Windows Scheduled Tasks (ops only).
# Run once (Admin recommended):
#   powershell -ExecutionPolicy Bypass -File scripts/ops/register_windows_tasks.ps1

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Py) { throw "python not found on PATH" }

$DailyScript = Join-Path $Root "scripts\ops\run_daily.ps1"
$DrillScript = Join-Path $Root "scripts\ops\run_restart_drill.ps1"

function Register-SoakTask {
    param(
        [string]$Name,
        [string]$ScriptPath,
        [datetime]$At,
        [string]$Description
    )
    $action = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`"" `
        -WorkingDirectory $Root
    $trigger = New-ScheduledTaskTrigger -Once -At $At -RepetitionInterval (New-TimeSpan -Days 1) -RepetitionDuration ([TimeSpan]::MaxValue)
    # For calendar-specific drills we register separate one-shot tasks below.
    if ($Name -like "*Daily*") {
        $trigger = New-ScheduledTaskTrigger -Daily -At $At
    }
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Description $Description | Out-Null
    Write-Host "Registered: $Name @ $At"
}

# Daily 09:30 Asia/Shanghai ≈ local machine clock (set PC timezone to China Standard Time)
Register-SoakTask -Name "SigForge-NativeSoak-Daily" -ScriptPath $DailyScript `
    -At ([datetime]"09:30") -Description "Native Soak daily recovery + report + notify"

# Restart drills (09:45 — after daily check)
$drills = @(
    @{ Name = "SigForge-NativeSoak-Drill-Day3"; Date = "2026-07-25 09:45" },
    @{ Name = "SigForge-NativeSoak-Drill-Day7"; Date = "2026-07-29 09:45" },
    @{ Name = "SigForge-NativeSoak-Drill-Day12"; Date = "2026-08-03 09:45" }
)
foreach ($d in $drills) {
    $action = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$DrillScript`"" `
        -WorkingDirectory $Root
    $when = [datetime]$d.Date
    $trigger = New-ScheduledTaskTrigger -Once -At $when
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries
    Unregister-ScheduledTask -TaskName $d.Name -Confirm:$false -ErrorAction SilentlyContinue
    Register-ScheduledTask -TaskName $d.Name -Action $action -Trigger $trigger -Settings $settings `
        -Description "Native Soak Restart Drill" | Out-Null
    Write-Host "Registered: $($d.Name) @ $when"
}

Write-Host ""
Write-Host "Done. Verify: Get-ScheduledTask -TaskName 'SigForge-NativeSoak*'"
Write-Host "Manual dry-run: powershell -File scripts\ops\run_daily.ps1"
