param(
    [string]$Root = "S:/sigforge/l1_forward",
    [string]$TaskName = "SigForgeForwardCollectorMonitor"
)

# Register the forward-collector monitor as a Windows Task Scheduler task that
# runs every 5 minutes. Requires administrator rights and a real (non-Session-0
# isolated) environment to verify end-to-end -> EXTERNAL / MANUAL VERIFICATION.
# This script is NOT executed by the agent; it is the deployment artifact.

$actionPath = Join-Path $PSScriptRoot "forward_collector_monitor_alert.ps1"
$action = "powershell -NoProfile -ExecutionPolicy Bypass -File `"$actionPath`" -Root `"$Root`""

Write-Output "Registering task '$TaskName' (every 5 minutes)..."
schtasks.exe /Create /TN $TaskName /TR $action /SC MINUTE /MO 5 /RL LIMITED /F

if ($LASTEXITCODE -eq 0) {
    Write-Output "Task registered. Verify: schtasks /Query /TN $TaskName"
    Write-Output "Manual check: run '$action' once and confirm exit code 0 = HEALTHY."
} else {
    Write-Output "Task registration failed (check admin rights)."
    exit 1
}
