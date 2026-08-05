# EP1 Phase 13: unregister ONLY the phase13 accumulation scheduled task.
# Other SigForge scheduled tasks are never touched.
$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Phase13-Accumulate"

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Unregistered scheduled task: $TaskName"
} else {
    Write-Host "Scheduled task not present: $TaskName"
}
