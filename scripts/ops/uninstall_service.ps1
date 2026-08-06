param(
    [string]$ServiceName = "SigForgeService",
    [switch]$WhatIf
)

# WP-02: stop + remove the SigForge Windows service (dry-run by default).
$ErrorActionPreference = "Stop"
$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $svc) {
    Write-Host "Service '$ServiceName' not found (nothing to uninstall)."
    exit 0
}
if ($WhatIf) {
    Write-Host "[DRY-RUN] would stop and remove service: $ServiceName"
    exit 0
}
nssm stop $ServiceName | Out-Null
nssm remove $ServiceName confirm | Out-Null
Write-Host "Removed: $ServiceName"
