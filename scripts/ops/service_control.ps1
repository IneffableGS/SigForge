param(
    [Parameter(Mandatory)]
    [ValidateSet("start", "stop", "restart", "status")]
    [string]$Action,
    [string]$ServiceName = "SigForgeService",
    [string]$DataDir = "data/soak_testnet_v2",
    [switch]$WhatIf
)

# Production Hardening Phase 2: NSSM service lifecycle control (dry-run by
# default). Install/uninstall keep their dedicated scripts.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path

if ($WhatIf) {
    Write-Host "[DRY-RUN] nssm $Action $ServiceName"
    exit 0
}

$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    throw "NSSM not found on PATH. Install NSSM (https://nssm.cc) first."
}

nssm $Action $ServiceName

if ($Action -in @("start", "restart")) {
    $hb = Join-Path $Root (Join-Path $DataDir "health\sigforge_heartbeat.json")
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        if (Test-Path $hb) {
            $raw = Get-Content $hb -Raw | ConvertFrom-Json
            $age = ((Get-Date).ToUniversalTime() - ([datetime]$raw.last_heartbeat_at)).TotalSeconds
            if ($age -lt 30) {
                Write-Host "Heartbeat fresh (age=$([math]::Round($age,1))s) -> runtime is serving"
                exit 0
            }
        }
        Start-Sleep -Seconds 5
    }
    Write-Host "WARNING: service started but heartbeat not fresh within 90s (check $hb)"
    exit 2
}
