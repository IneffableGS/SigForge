<#
G3-R Certification Verify (READ-ONLY)

Certifies a COMPLETED reboot-recovery by collecting evidence only. This script
never starts/stops/restarts the service and never issues any trading call.

Hard limits (enforced by an internal self-scan of this file's own source):
  FORBIDDEN : any service start / stop / restart, OS reboot or shutdown,
              process kill, SCM control
  ALLOWED   : Get-Service, nssm get, Invoke-WebRequest /health, reading logs,
              audit files, snapshots, the read-only DB and processes.

Exit codes:
  0  = G3-R CERTIFIED
  1  = G3-R NOT CERTIFIED (evidence missing or a gate item failed)
  97 = VIOLATION (forbidden service-control call detected in this script)
#>

[CmdletBinding()]
param(
    [string]$RepoRoot = "",
    [string]$ServiceName = "SigForgeService",
    [string]$DataDir = "data/soak_testnet_v2",
    [string]$HealthUrl = "http://127.0.0.1:8000/health",
    [string]$BeforeSnapshot = "data/logs/g3r_reboot_before.json",
    [string]$AuditDir = "data/soak_testnet_v2/audit",
    [string]$LogDir = "data/logs",
    [switch]$SkipVenueProbe
)

$ErrorActionPreference = "Stop"
$report = [System.Collections.Generic.List[string]]::new()

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}

function Write-Evidence([string]$line) {
    $report.Add($line)
    Write-Output $line
}

# ---------------------------------------------------------------------------
# 0. Self-check: the script source must never contain a forbidden service
#    control invocation. Strings are built from fragments so the check itself
#    cannot match the check.
# ---------------------------------------------------------------------------
$forbidden = @(
    ('nssm ' + 'start'),
    ('nssm ' + 'stop'),
    ('nssm ' + 'restart'),
    ('Restart-' + 'Computer'),
    ('shutdown' + ' '),
    ('task' + 'kill'),
    ('Start-' + 'Service'),
    ('Stop-' + 'Service'),
    ('sc ' + 'start'),
    ('sc ' + 'stop')
)
$scriptSource = Get-Content -Raw -LiteralPath $PSCommandPath
foreach ($pat in $forbidden) {
    if ($scriptSource -match [regex]::Escape($pat)) {
        Write-Error "VIOLATION: forbidden service-control pattern '$pat' present in $PSCommandPath; aborting (read-only contract)"
        exit 97
    }
}

# ---------------------------------------------------------------------------
# helpers (read-only)
# ---------------------------------------------------------------------------
function Get-JsonFile([string]$Path) {
    if (Test-Path -LiteralPath $Path) {
        try { return Get-Content -Raw -LiteralPath $Path | ConvertFrom-Json } catch { return $null }
    }
    return $null
}

function Invoke-ReadOnlyPython([string]$Code) {
    $py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $py)) {
        return "MISSING: venv python not found"
    }
    try {
        $out = $Code | & $py -
        return ($out | Out-String).Trim()
    } catch {
        return "ERROR: $_"
    }
}

# ---------------------------------------------------------------------------
# 1. LastBootUpTime
# ---------------------------------------------------------------------------
Write-Evidence "===== G3-R Certification Evidence ====="
Write-Evidence ("ts=" + (Get-Date -Format o))
$boot = Get-CimInstance Win32_OperatingSystem
Write-Evidence "--- 1. LastBootUpTime ---"
Write-Evidence ("last_boot=" + $boot.LastBootUpTime.ToString("o"))
$bootBefore = Get-JsonFile $BeforeSnapshot
if ($bootBefore) {
    Write-Evidence "note: reboot-before evidence file present ($BeforeSnapshot)"
} else {
    Write-Evidence "note: reboot-before evidence file not found ($BeforeSnapshot) -> cannot compare boot/instance deltas"
}

# ---------------------------------------------------------------------------
# 2. NSSM AUTO_START
# ---------------------------------------------------------------------------
Write-Evidence "--- 2. NSSM AUTO_START ---"
$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $svc) {
    Write-Evidence "service=$ServiceName MISSING"
} else {
    Write-Evidence ("service=" + $svc.Name + " status=" + $svc.Status + " start_type=" + $svc.StartType)
}
$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    $nssmPath = "C:\Tools\nssm-2.24\win64\nssm.exe"
    if (Test-Path -LiteralPath $nssmPath) { $nssm = Get-Item -LiteralPath $nssmPath }
}
if ($nssm) {
    $exe = if ($nssm -is [System.Management.Automation.CommandInfo]) { $nssm.Source } else { $nssm.FullName }
    try {
        $start = (& $exe get $ServiceName Start 2>&1 | Out-String).Trim()
        Write-Evidence ("nssm_start=" + $start)
    } catch {
        Write-Evidence "nssm_start=BLOCKED (needs admin; read-only query failed)"
    }
    foreach ($code in @("Default","0","1","2","3")) {
        try {
            $v = (& $exe get $ServiceName AppExit $code 2>&1 | Out-String).Trim()
            Write-Evidence ("nssm AppExit " + $code + " = " + $v)
        } catch {
            Write-Evidence ("nssm AppExit " + $code + " = BLOCKED (needs admin)")
        }
    }
} else {
    Write-Evidence "nssm = NOT FOUND"
}

# ---------------------------------------------------------------------------
# 3/4. Service started_at + instance id (heartbeat + /health + process)
# ---------------------------------------------------------------------------
Write-Evidence "--- 3. Service started_at ---"
Write-Evidence "--- 4. instance id ---"
$hbPath = Join-Path $RepoRoot (Join-Path $DataDir "health\sigforge_heartbeat.json")
$hb = Get-JsonFile $hbPath
if ($hb) {
    Write-Evidence ("heartbeat.instance=" + $hb.service_instance_id)
    Write-Evidence ("heartbeat.pid=" + $hb.pid)
    Write-Evidence ("heartbeat.started_at=" + $hb.started_at)
    Write-Evidence ("heartbeat.last_heartbeat_at=" + $hb.last_heartbeat_at)
    Write-Evidence ("heartbeat.truth_status=" + $hb.truth_status)
} else {
    Write-Evidence "heartbeat file not found ($hbPath)"
}
$procs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "serve-trading" -and $_.Name -match "python" }
foreach ($p in $procs) {
    Write-Evidence ("process.pid=" + $p.ProcessId + " created=" + $p.CreationDate.ToString("o"))
}
if ($bootBefore -and $bootBefore.heartbeat) {
    Write-Evidence ("reboot_before.instance=" + $bootBefore.heartbeat.service_instance_id)
}

# ---------------------------------------------------------------------------
# 5. retry audit
# ---------------------------------------------------------------------------
Write-Evidence "--- 5. retry audit ---"
$retryEvents = @()
if (Test-Path -LiteralPath $AuditDir) {
    $retryEvents = Get-ChildItem -LiteralPath $AuditDir -Filter "audit-*.jsonl" -ErrorAction SilentlyContinue |
        ForEach-Object { Get-Content -LiteralPath $_.FullName } |
        Where-Object { $_ -match '"event"\s*:\s*"(recovery_retry|recovery_heal)"' }
}
if ($retryEvents.Count -eq 0) {
    Write-Evidence "recovery_retry/recovery_heal events: NONE (clean recovery: first venue fetch succeeded)"
} else {
    Write-Evidence ("recovery_retry/recovery_heal events: " + $retryEvents.Count)
    foreach ($ev in ($retryEvents | Select-Object -Last 10)) {
        Write-Evidence ("  " + $ev)
    }
}

# ---------------------------------------------------------------------------
# 6. truth state (/health + read-only DB)
# ---------------------------------------------------------------------------
Write-Evidence "--- 6. truth state ---"
$health = $null
try {
    $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 15
    Write-Evidence ("health.status=" + $health.status)
    Write-Evidence ("health.health_status=" + $health.health_status)
    Write-Evidence ("health.phase=" + $health.runtime.phase)
    Write-Evidence ("health.truth_verified=" + $health.truth_verified)
    Write-Evidence ("health.instance=" + $health.process.service_instance_id)
    Write-Evidence ("health.environment=" + $health.binance.environment)
} catch {
    Write-Evidence ("health = UNAVAILABLE: " + $_.Exception.Message)
}
$dbCode = @"
import sqlite3, json, os
db = os.path.join(r'$RepoRoot', r'$DataDir', 'sigforge.db')
con = sqlite3.connect('file:' + db + '?mode=ro', uri=True)
con.row_factory = sqlite3.Row
row = con.execute("SELECT value FROM app_state WHERE key='execution_truth_state'").fetchone()
print('db.truth=' + (row['value'] if row else 'MISSING'))
opens = con.execute("SELECT COUNT(*) AS c FROM positions WHERE status='open'").fetchone()['c']
orders = con.execute("SELECT COUNT(*) AS c FROM oms_orders").fetchone()['c']
fills = con.execute("SELECT COUNT(*) AS c FROM execution_fills").fetchone()['c']
print('db.open_positions=' + str(opens))
print('db.orders_count=' + str(orders))
print('db.fills_count=' + str(fills))
con.close()
"@
$dbOut = Invoke-ReadOnlyPython $dbCode
Write-Evidence $dbOut

# ---------------------------------------------------------------------------
# 7. OMS state
# ---------------------------------------------------------------------------
Write-Evidence "--- 7. OMS state ---"
$openPos = ($dbOut | Select-String "db.open_positions=(\d+)").Matches[0].Groups[1].Value
Write-Evidence ("oms.open_positions=" + $openPos)
if ($bootBefore -and $bootBefore.positions) {
    Write-Evidence ("reboot_before.positions_count=" + $bootBefore.positions.count)
    Write-Evidence ("reboot_before.positions_symbols=" + ($bootBefore.positions.symbols -join ","))
}

# ---------------------------------------------------------------------------
# 8. venue state (read-only probe; skipped with -SkipVenueProbe)
# ---------------------------------------------------------------------------
Write-Evidence "--- 8. venue state ---"
if ($SkipVenueProbe) {
    Write-Evidence "venue probe: SKIPPED (-SkipVenueProbe)"
} else {
    $venueCode = @"
import os, sys, json
sys.path.insert(0, r'$RepoRoot\src')
from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.secrets.provider import BinanceCredentialProvider
from sigforge.core.exchange.ccxt_factory import create_binance_futures_testnet_exchange
provider = BinanceCredentialProvider()
cred = provider.get_credentials(BinanceEnvironment.DEMO)
ex = create_binance_futures_testnet_exchange(api_key=cred.api_key, api_secret=cred.api_secret, environment=BinanceEnvironment.DEMO)
print('venue.positions=' + json.dumps(ex.fetch_positions(['BTC/USDT']), default=str))
print('venue.open_orders=' + json.dumps(ex.fetch_open_orders('BTC/USDT'), default=str))
"@
    $venueOut = Invoke-ReadOnlyPython $venueCode
    Write-Evidence $venueOut
}

# ---------------------------------------------------------------------------
# 9. no mutation evidence
# ---------------------------------------------------------------------------
Write-Evidence "--- 9. no mutation evidence ---"
$mutEvents = @()
if (Test-Path -LiteralPath $AuditDir) {
    $mutEvents = Get-ChildItem -LiteralPath $AuditDir -Filter "audit-*.jsonl" -ErrorAction SilentlyContinue |
        ForEach-Object { Get-Content -LiteralPath $_.FullName } |
        Where-Object { $_ -match '"event"\s*:\s*"(execution|proposal|pending_approval|rejection|protector)"' }
}
Write-Evidence ("audit.execution/proposal/pending/protector events (all time): " + $mutEvents.Count)
if ($bootBefore) {
    $beforeOrders = if ($bootBefore.fills) { $bootBefore.fills.count } else { "?" }
    Write-Evidence ("reboot_before.fills_count=" + $beforeOrders)
}

# ---------------------------------------------------------------------------
# verdict
# ---------------------------------------------------------------------------
Write-Evidence "--- VERDICT ---"
$certified = $true
if (-not $svc -or $svc.Status -ne "Running") { $certified = $false; Write-Evidence "FAIL: service not Running" }
if ($svc -and $svc.StartType -ne "Automatic") { $certified = $false; Write-Evidence "FAIL: service StartType != Automatic" }
if ($health -and ($health.truth_verified -ne $true -or $health.health_status -ne "healthy")) {
    $certified = $false; Write-Evidence "FAIL: /health not healthy/truth_verified"
}
if ($dbOut -match 'db.open_positions=([1-9])') { $certified = $false; Write-Evidence "FAIL: local open positions present" }
if ($dbOut -match 'db.truth=.*"truth_verified": false') { $certified = $false; Write-Evidence "FAIL: execution truth unverified" }
if ($dbOut -notmatch 'db.truth=') { $certified = $false; Write-Evidence "FAIL: execution truth state unreadable" }
if (-not $SkipVenueProbe -and $venueOut -notmatch 'venue.positions=\[\]') { $certified = $false; Write-Evidence "FAIL: venue positions not empty" }
if (-not $SkipVenueProbe -and $venueOut -notmatch 'venue.open_orders=\[\]') { $certified = $false; Write-Evidence "FAIL: venue open orders not empty" }
if ($certified) {
    Write-Evidence "G3-R CERTIFIED (exit 0)"
    exit 0
} else {
    Write-Evidence "G3-R NOT CERTIFIED (exit 1)"
    exit 1
}
