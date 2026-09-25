param(
    [string]$Root = "S:/sigforge/l1_forward",
    [string]$PythonExe = "python",
    [double]$BudgetGb = 30.0,
    [double]$WarnGb = 10.0,
    [double]$CritGb = 5.0
)

# Scheduled action for the forward-collector ops monitor (every 5 minutes).
# exit 0 (HEALTHY) -> no action; non-zero (ALERT) -> append a timestamped line
# to {Root}/logs/monitor-alerts.log (append-only). NEVER blind-restarts.
# Default -PythonExe/-BudgetGb/-WarnGb/-CritGb preserve the legacy behavior.

$out = & $PythonExe -m sigforge.layer1_data.sources.bookticker monitor `
    --root $Root `
    --budget-gb $BudgetGb `
    --warn-gb $WarnGb `
    --crit-gb $CritGb 2>$null
$code = $LASTEXITCODE

if ($code -ne 0) {
    $summary = ($out | Out-String).Trim()
    if ($summary.Length -gt 500) {
        $summary = $summary.Substring(0, 500) + "..."
    }
    $logDir = Join-Path $Root "logs"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $log = Join-Path $logDir "monitor-alerts.log"
    & $PythonExe -m sigforge.layer1_data.sources.bookticker.ops_alert append `
        --log $log --exit $code --summary $summary
}

exit $code
