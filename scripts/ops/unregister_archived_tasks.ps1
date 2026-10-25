# Unregister the SigForge scheduled tasks archived under HG-AUDIT-1025-10/-11.
# Run once from an ELEVATED PowerShell: some tasks were registered with admin
# rights and refuse removal from a normal session (0x80070005).
#   powershell -ExecutionPolicy Bypass -File scripts/ops/unregister_archived_tasks.ps1
#
# Only tasks listed in data/ops/archived_tasks/archive_manifest.json whose XML
# export exists and that are still Disabled are removed; nothing else is touched.

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Dir = Join-Path $Root "data\ops\archived_tasks"
$Manifest = Get-Content (Join-Path $Dir "archive_manifest.json") -Raw | ConvertFrom-Json

foreach ($entry in $Manifest) {
    $task = Get-ScheduledTask -TaskName $entry.task -TaskPath $entry.path -ErrorAction SilentlyContinue
    if (-not $task) { Write-Host "already removed: $($entry.task)"; continue }
    if (-not (Test-Path (Join-Path $Dir $entry.xml))) { Write-Host "SKIP (no archive): $($entry.task)"; continue }
    if ($task.State -ne "Disabled") { Write-Host "SKIP (not disabled): $($entry.task)"; continue }
    Unregister-ScheduledTask -TaskName $entry.task -TaskPath $entry.path -Confirm:$false
    Write-Host "unregistered: $($entry.task)"
}
