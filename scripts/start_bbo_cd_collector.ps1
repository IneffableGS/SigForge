<#
Research-unit launcher (operator config layer) for
H-BBO-CD-BTCUSDT-H6 BTC-only Current-Data-Only collection.

- Reads config/research/bbo_cd_collector.json (single source of truth).
- Validates: exactly BTCUSDT; isolated research root; capacity bound.
- NEVER starts unless the caller passes -Start explicitly.
- Does NOT touch the existing 19-symbol production/user launcher
  (scripts/start_bookticker_collector.ps1) or any historical workflow.
#>
param(
    [switch]$Start,
    [string]$Config = "config/research/bbo_cd_collector.json"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$cfgPath = Join-Path $repoRoot $Config
$cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json

$symbols = @($cfg.symbols)
if ($symbols.Count -ne 1 -or $symbols[0] -ne "BTCUSDT") {
    throw "bbo_cd launcher: config must contain exactly BTCUSDT (got: $($symbols -join ','))"
}
if ($cfg.root -eq "S:/sigforge/l1_spike") {
    throw "bbo_cd launcher: root must be isolated from the 19-symbol spike root"
}
if ([double]$cfg.allocatable_capacity_gb -le 0) {
    throw "bbo_cd launcher: allocatable_capacity_gb must be positive"
}
if ($cfg.watermark.auto_delete -ne $false) {
    throw "bbo_cd launcher: watermark auto_delete must be false"
}

$resolved = [ordered]@{
    unit_id      = $cfg.unit_id
    symbols      = $symbols
    root         = $cfg.root
    capacity_gb  = $cfg.allocatable_capacity_gb
    retention    = $cfg.retention_mode
    claim_boundary = $cfg.claim_boundary
    status       = "CONFIGURED / NOT STARTED"
    start_requested = [bool]$Start
}
Write-Output ($resolved | ConvertTo-Json -Compress)

if (-not $Start) {
    Write-Output "CONFIG OK (not started; pass -Start to launch after Human Gate)"
    exit 0
}

# Explicit launch path (only after the Data Acquisition Human Gate).
$argList = @(
    "-m", "sigforge.layer1_data.sources.bookticker", "run",
    "--root", $cfg.root,
    "--symbols", "BTCUSDT",
    "--days", "0",
    "--storage-guard",
    "--capacity-gb", ([string]$cfg.allocatable_capacity_gb),
    "--utc-clock-check"
)
$stamp = Get-Date -Format "yyyyMMddTHHmmssZ"
$logDir = Join-Path $cfg.root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$outLog = Join-Path $logDir "bbo-cd-$stamp.out.log"
$errLog = Join-Path $logDir "bbo-cd-$stamp.err.log"
$pidFile = Join-Path $logDir "bbo-cd-$stamp.pid"
$proc = Start-Process `
    -FilePath "python" `
    -ArgumentList $argList `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog `
    -WindowStyle Hidden `
    -PassThru
Set-Content -Path $pidFile -Value $proc.Id
Write-Output "PID=$($proc.Id) OUT=$outLog ERR=$errLog"
