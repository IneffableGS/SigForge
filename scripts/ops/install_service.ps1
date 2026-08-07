param(
    [string]$ConfigDir = "config/soak_testnet",
    [string]$DataDir = "data/soak_testnet",
    [string]$ServiceName = "SigForgeService",
    [string]$Env = "testnet",
    [switch]$WhatIf
)

# WP-02: install SigForge as a Windows service via NSSM (dry-run by default).
# Never embeds secrets; environment comes from D:\SigForge\.env at runtime.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$LogDir = Join-Path $Root "data\logs"

if (-not (Test-Path $Python)) {
    throw "venv python not found: $Python"
}
if ($ConfigDir -eq "config" -or $ConfigDir -eq ".\config") {
    throw "analysis profile is not allowed as a service profile; use config/soak_testnet"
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
Write-Host "  entry       : sig-forge serve-trading (execution-enabled trading runtime)"
Write-Host "  config-dir  : $ConfigDir"
Write-Host "  data-dir    : $DataDir"
Write-Host "  working dir : $Root"
if ($WhatIf) {
    Write-Host "[DRY-RUN] would run: nssm install $ServiceName $Python"
    Write-Host "[DRY-RUN] would set AppParameters: $($ServiceArgs -join ' ')"
    Write-Host "[DRY-RUN] would set Start=SERVICE_AUTO_START, AppExit=Restart, AppRestartDelay=5000"
    Write-Host "[DRY-RUN] would set AppStdout/AppStderr under $LogDir"
    Write-Host "[DRY-RUN] would set AppStopMethodConsole=30000 (graceful stop timeout)"
    exit 0
}

$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    throw "NSSM not found on PATH. Install NSSM (https://nssm.cc) first."
}

nssm install $ServiceName $Python | Out-Null
nssm set $ServiceName AppParameters ($ServiceArgs -join " ") | Out-Null
nssm set $ServiceName AppDirectory $Root | Out-Null
nssm set $ServiceName Start SERVICE_AUTO_START | Out-Null
nssm set $ServiceName AppExit Default Restart | Out-Null
nssm set $ServiceName AppRestartDelay 5000 | Out-Null
nssm set $ServiceName AppStdout $StdoutLog | Out-Null
nssm set $ServiceName AppStderr $StderrLog | Out-Null
nssm set $ServiceName AppStopMethodConsole 30000 | Out-Null
Write-Host "Installed. Start with: nssm start $ServiceName"
