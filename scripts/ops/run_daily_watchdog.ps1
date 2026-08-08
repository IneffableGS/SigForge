# Native Soak — miss-report watchdog.
# If today's daily-report JSON is missing, re-run daily_check (+ notify).
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$logDir = Join-Path $Root "data\soak_testnet_v2\ops\daily"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$day = Get-Date -Format "yyyy-MM-dd"
$log = Join-Path $logDir "watchdog-$stamp.log"
$report = Join-Path $logDir "daily-report-$day.json"

function Write-Log([string]$Msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Msg"
    Add-Content -Path $log -Value $line -Encoding UTF8
    Write-Output $line
}

Write-Log "=== Native Soak Daily Watchdog $stamp ==="
Write-Log "expect_report=$report"

if ((Test-Path $report) -and ((Get-Item $report).Length -gt 64)) {
    Write-Log "OK: daily report already present — skip"
    exit 0
}

Write-Log "MISSING: daily report — invoking run_daily.ps1"
& powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden `
    -File (Join-Path $Root "scripts\ops\run_daily.ps1") 2>&1 | ForEach-Object {
    $s = "$_"
    Add-Content -Path $log -Value $s -Encoding UTF8
    Write-Output $s
}
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 1 }

if ((Test-Path $report) -and ((Get-Item $report).Length -gt 64)) {
    Write-Log "RECOVERED: report written after watchdog re-run exit=$code"
    exit 0
}

Write-Log "FATAL: still no report after watchdog exit=$code"
exit $(if ($code -ne 0) { $code } else { 2 })
