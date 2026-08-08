param(
    [string]$ServiceName = "SigForgeService",
    [string]$DataDir = "data/soak_testnet_v2"
)

# WP-02: show service + heartbeat status (read-only).
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($svc) {
    Write-Host "Service: $ServiceName"
    Write-Host "  Status : $($svc.Status)"
    Write-Host "  StartType: $($svc.StartType)"
} else {
    Write-Host "Service: $ServiceName NOT INSTALLED"
}
$hb = Join-Path $Root (Join-Path $DataDir "health\sigforge_heartbeat.json")
if (Test-Path $hb) {
    $raw = Get-Content $hb -Raw | ConvertFrom-Json
    Write-Host "Heartbeat:"
    Write-Host "  last_heartbeat_at : $($raw.last_heartbeat_at)"
    Write-Host "  profile_role       : $($raw.profile_role)"
    Write-Host "  runtime_mode       : $($raw.runtime_mode)"
    Write-Host "  safety_state       : $($raw.safety_state)"
    Write-Host "  truth_status       : $($raw.truth_status)"
    Write-Host "  pending_approvals  : $($raw.pending_approval_count)"
} else {
    Write-Host "Heartbeat: NOT FOUND ($hb)"
}
