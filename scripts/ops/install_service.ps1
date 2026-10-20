param(
    [string]$ConfigDir = "config/soak_demo",
    [string]$DataDir = "data/soak_demo",
    [string]$ServiceName = "SigForgeService",
    [string]$Env = "demo",
    [switch]$Start,
    [switch]$WhatIf
)

# WP-02 / Production Hardening Phase 2: install (or re-apply) the SigForge
# trading runtime as a Windows service via NSSM (dry-run by default).
# Idempotent: re-running re-applies AppParameters and restarts the service.
# Never embeds secrets; environment comes from D:\SigForge\.env at runtime.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$LogDir = Join-Path $Root "data\logs"

function Wait-ServiceStatus {
    param(
        [string]$Name,
        [string]$Expected,
        [int]$TimeoutSec = 90
    )
    # P1-3: poll Get-Service until the SCM reaches the expected state, so an
    # nssm stop that returns STOP_PENDING (graceful 30s console shutdown) can
    # never race a subsequent start.
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $state = "MISSING"
    do {
        Start-Sleep -Milliseconds 500
        $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
        $state = if ($svc) { $svc.Status.ToString() } else { "MISSING" }
    } while ($state -ne $Expected -and (Get-Date) -lt $deadline)
    if ($state -ne $Expected) {
        throw "Service '$Name' did not reach '$Expected' within ${TimeoutSec}s (current=$state)"
    }
    return $state
}

if (-not (Test-Path $Python)) {
    throw "venv python not found: $Python"
}
if ($ConfigDir -eq "config" -or $ConfigDir -eq ".\config") {
    throw "analysis profile is not allowed as a service profile; use config/soak_demo"
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$StdoutLog = Join-Path $LogDir "service_stdout.log"
$StderrLog = Join-Path $LogDir "service_stderr.log"
$ServiceArgs = @(
    "-m", "sigforge.cli.main", "serve-trading",
    "--env", $Env,
    "--config-dir", $ConfigDir,
    "--data-dir", $DataDir,
    "--host", "127.0.0.1",
    "--port", "8000"
)

Write-Host "Installing service: $ServiceName"
Write-Host "  python      : $Python"
Write-Host "  entry       : python -m sigforge.cli.main serve-trading (execution-enabled trading runtime)"
Write-Host "  config-dir  : $ConfigDir"
Write-Host "  data-dir    : $DataDir"
Write-Host "  working dir : $Root"
if ($WhatIf) {
    $existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    $op = if ($existing) { "re-apply settings + restart" } else { "install" }
    Write-Host "[DRY-RUN] mode: $op"
    Write-Host "[DRY-RUN] would run: nssm install $ServiceName $Python (idempotent)"
    Write-Host "[DRY-RUN] would set AppParameters: $($ServiceArgs -join ' ')"
    Write-Host "[DRY-RUN] would set Start=SERVICE_AUTO_START, AppRestartDelay=5000"
    Write-Host "[DRY-RUN] would set AppExit: Default=Restart, 0=Exit, 1=Restart, 2=Exit, 3=Exit"
    Write-Host "[DRY-RUN] would set AppStdout/AppStderr under $LogDir"
    Write-Host "[DRY-RUN] would set AppStopMethodConsole=30000 (graceful stop timeout)"
    if ($Start) {
        Write-Host "[DRY-RUN] would start/restart the service"
    }
    exit 0
}

$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    throw "NSSM not found on PATH. Install NSSM (https://nssm.cc) first."
}

$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Service '$ServiceName' exists -> re-applying settings"
    if ($existing.Status -eq "Running") {
        try {
            nssm stop $ServiceName | Out-Null
        } catch {
            Write-Host "stop signaled (may be STOP_PENDING); waiting for STOPPED..."
        }
        Wait-ServiceStatus -Name $ServiceName -Expected "Stopped" -TimeoutSec 60
    }
} else {
    nssm install $ServiceName $Python | Out-Null
}
nssm set $ServiceName AppParameters ($ServiceArgs -join " ") | Out-Null
nssm set $ServiceName AppDirectory $Root | Out-Null
nssm set $ServiceName Start SERVICE_AUTO_START | Out-Null
# F-6 exit-code contract (sigforge.contracts.exit_codes.ExitCode):
#   0 = OK              -> Exit       (normal/controlled shutdown)
#   1 = UNEXPECTED_CRASH-> Restart    (unhandled exception; auto-recover)
#   2 = SAFETY_BLOCK    -> Exit       (truth/policy fail-closed refusal;
#                                       never restart-loop on a held lock or a
#                                       blocked truth gate)
#   3 = CONFIG_ERROR    -> Exit       (config/env prevents startup; no loop)
# Default -> Restart covers any other (e.g. native crash codes).
nssm set $ServiceName AppExit Default Restart | Out-Null
nssm set $ServiceName AppExit 0 Exit | Out-Null
nssm set $ServiceName AppExit 1 Restart | Out-Null
nssm set $ServiceName AppExit 2 Exit | Out-Null
nssm set $ServiceName AppExit 3 Exit | Out-Null
nssm set $ServiceName AppRestartDelay 5000 | Out-Null
nssm set $ServiceName AppStdout $StdoutLog | Out-Null
nssm set $ServiceName AppStderr $StderrLog | Out-Null
nssm set $ServiceName AppStopMethodConsole 30000 | Out-Null
if ($Start) {
    nssm start $ServiceName | Out-Null
    Wait-ServiceStatus -Name $ServiceName -Expected "Running" -TimeoutSec 90
    Write-Host "Service started: $ServiceName (verified Running)"
} elseif ($existing) {
    nssm start $ServiceName | Out-Null
    Wait-ServiceStatus -Name $ServiceName -Expected "Running" -TimeoutSec 90
    Write-Host "Service restarted: $ServiceName (verified Running)"
} else {
    Write-Host "Installed. Start with: nssm start $ServiceName"
}
