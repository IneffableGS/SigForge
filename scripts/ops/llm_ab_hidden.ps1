# Hidden launcher for the OI-27 LLM-component A/B (Task Scheduler safe).
# Records analyze_fast vs single_deep for six liquid symbols on the same bar (12 pairs a
# day at the 08:10 / 20:10 triggers; 12 h horizon, so two non-overlapping samples per
# symbol per day; target ~120 pairs by 2026-11-13, OI-27), then scores
# every pair whose horizon has passed. Research data only (data/research/llm_ab/).
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$env:PYTHONIOENCODING = "utf-8"

$Py = $null
try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
if (-not $Py) {
    $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $fallback) { $Py = $fallback }
}
if (-not $Py) { exit 127 }

$Dir = Join-Path $Root "data\research\llm_ab"
New-Item -ItemType Directory -Force $Dir | Out-Null
$Log = Join-Path $Dir "runs.log"
$Stamp = (Get-Date).ToUniversalTime().ToString("s") + "Z"

Add-Content -Path $Log -Value "=== $Stamp record" -Encoding utf8
& $Py (Join-Path $PSScriptRoot "..\research\llm_component_ab.py") record --symbols BTC/USDT ETH/USDT SOL/USDT XRP/USDT BNB/USDT DOGE/USDT *>> $Log
$recordRc = $LASTEXITCODE
Add-Content -Path $Log -Value "=== $Stamp evaluate (record rc=$recordRc)" -Encoding utf8
& $Py (Join-Path $PSScriptRoot "..\research\llm_component_ab.py") evaluate *>> $Log
exit $recordRc
