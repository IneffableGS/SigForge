# Daily gate checklist — run from repo root
# Usage: powershell -ExecutionPolicy Bypass -File scripts/daily_gate_check.ps1

$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot\..

$stamp = Get-Date -Format "yyyy-MM-dd"
$outDir = "data/ops"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$report = [ordered]@{
    date = $stamp
    checks = @()
    sample_progress = $null
    ops_gate = $null
    gate_ready = $false
    ok = $true
}

function Add-Check($name, [bool]$pass, $detail) {
    $script:report.checks += [ordered]@{ name = $name; pass = $pass; detail = $detail }
    if (-not $pass) { $script:report.ok = $false }
    $color = if ($pass) { "Green" } else { "Red" }
    Write-Host ("[{0}] {1} — {2}" -f $(if ($pass) { "PASS" } else { "FAIL" }), $name, $detail) -ForegroundColor $color
}

Write-Host "=== Daily Gate Check ($stamp) ===" -ForegroundColor Cyan

# A1 single FT
& "$PSScriptRoot\freqtrade_ensure_single.ps1" 2>&1 | Out-Null
Add-Check "A1_single_ft" ($LASTEXITCODE -eq 0) "freqtrade_ensure_single exit=$LASTEXITCODE"

# A2 heartbeat
$hbOk = $false
$hbDetail = "missing"
if (Test-Path "data/freqtrade_heartbeat.json") {
    try {
        $hb = Get-Content "data/freqtrade_heartbeat.json" -Raw | ConvertFrom-Json
        $age = ([datetimeoffset]::UtcNow - [datetimeoffset]::Parse($hb.timestamp)).TotalSeconds
        $hbOk = ($age -lt 120) -and ($hb.source -eq "SigForgeSignalStrategy")
        $hbDetail = "age=${age:N0}s pid=$($hb.pid) source=$($hb.source)"
    } catch {
        $hbDetail = "parse error"
    }
}
Add-Check "A2_heartbeat" $hbOk $hbDetail

# A3 serve (retry — BGE load can delay first health after restart)
$serveOk = $false
$serveBody = ""
for ($i = 0; $i -lt 3; $i++) {
    try {
        $r = curl.exe -s -m 15 http://127.0.0.1:8000/health 2>$null
        if ($r -is [System.Array]) { $r = ($r -join "") }
        $serveBody = [string]$r
        if ($serveBody -match '"status"\s*:\s*"ok"') {
            $serveOk = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 3
}
Add-Check "A3_serve" $serveOk $(if ($serveBody) { $serveBody.Trim() } else { "no response" })

# A4 bridge path + wrong db (empty stale file from pre-fix serve is ok after cleanup)
$wrongDbPath = "data/data/sigforge_signals.db"
$wrongDb = $false
if (Test-Path $wrongDbPath) {
    $wrongDb = (Get-Item $wrongDbPath).Length -gt 8192
}
$healthOut = python -m sigforge.cli.main admin freqtrade-health 2>&1 | Out-String
$bridgeOk = ($healthOut -match "data\\sigforge_signals\.db") -and (-not $wrongDb)
Add-Check "A4_bridge" $bridgeOk ("wrong_db=$wrongDb; " + ($healthOut -replace "`n", " ").Trim())

# A5 cron fill-ingest
$cronOk = $false
$cronDetail = "task missing"
$t = Get-ScheduledTask -TaskName "SigForge-FillIngest" -ErrorAction SilentlyContinue
if ($t) {
    $cronOk = $t.State -in @("Ready", "Running")
    $cronDetail = "state=$($t.State)"
}
Add-Check "A5_cron_fill_ingest" $cronOk $cronDetail

# B1 fill-ingest
$ingestJson = & python -m sigforge.cli.main admin fill-ingest --json 2>$null | Out-String
$ingestOk = $LASTEXITCODE -eq 0
Add-Check "B1_fill_ingest" $ingestOk ($ingestJson.Trim())

# B2-B4 alpha-report
$alphaJson = & python -m sigforge.cli.main admin alpha-report --json 2>$null | Out-String
$alphaOk = $LASTEXITCODE -eq 0
try {
    $jsonStart = $alphaJson.IndexOf("{")
    $jsonBody = if ($jsonStart -ge 0) { $alphaJson.Substring($jsonStart) } else { $alphaJson }
    $alpha = $jsonBody | ConvertFrom-Json
    $sp = $alpha.sample_progress
    if ($sp) {
        $report.sample_progress = $sp
        $report.gate_ready = [bool]$sp.gate_ready
        Add-Check "B2_live_count" ($sp.live_count -ge 0) ("{0}/{1}" -f $sp.live_count, $sp.min_samples)
        Add-Check "B3_soak" ([bool]$sp.soak_ready -or $sp.live_count -lt $sp.min_samples) ("{0}/{1}d ready=$($sp.soak_ready)" -f $sp.soak_days, $sp.soak_days_target)
        $gateDetail = "gate_ready=$($sp.gate_ready) $($sp.message)"
        if ([bool]$sp.gate_ready) {
            Add-Check "B4_gate_ready" $true $gateDetail
        } else {
            Write-Host ("[INFO] B4_gate_ready — {0}" -f $gateDetail) -ForegroundColor Yellow
        }
    }
} catch {
    Add-Check "B2_alpha_parse" $false "JSON parse failed"
}

# B4 OpsGate Go/No-Go
$opsJson = & python -m sigforge.cli.main admin ops-gate --json 2>$null | Out-String
$opsExit = $LASTEXITCODE
try {
    $opsStart = $opsJson.IndexOf("{")
    $opsBody = if ($opsStart -ge 0) { $opsJson.Substring($opsStart) } else { $opsJson }
    $ops = $opsBody | ConvertFrom-Json
    $report.ops_gate = $ops
    $opsOk = ($opsExit -eq 0) -and ($ops.verdict -ne "no_go")
    $opsDetail = "verdict=$($ops.verdict) reason=$($ops.reason)"
    if ($ops.verdict -eq "no_go") {
        $opsDetail += " (early soak may need alpha.ops_gate.force_open=true)"
    }
    Add-Check "B4_ops_gate" $opsOk $opsDetail
} catch {
    Add-Check "B4_ops_gate" $false "ops-gate JSON parse failed exit=$opsExit"
}

# B5 pending
$pendingOk = $healthOut -match "pending_count=0" -or $healthOut -match "pending_count:\s*0"
Add-Check "B5_pending" $pendingOk "see freqtrade-health above"

$outPath = Join-Path $outDir "daily-check-$stamp.json"
$report | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 $outPath
Write-Host "`nSaved: $outPath" -ForegroundColor Cyan
Write-Host ("Overall: {0}" -f $(if ($report.ok) { "OK (infra green; gate may still be false)" } else { "ACTION REQUIRED" }))

if (-not $report.ok) {
    Write-Host "`nSuggested fixes:" -ForegroundColor Yellow
    Write-Host "  powershell -File scripts/freqtrade_ensure_single.ps1 -Fix"
    Write-Host "  powershell -File scripts/cleanup_wrong_signal_db_path.ps1"
    Write-Host "  powershell -File scripts/register_fill_ingest_task.ps1"
    Write-Host "  Early soak: set alpha.ops_gate.force_open=true only for intentional testnet/live opens"
    exit 1
}
exit 0
