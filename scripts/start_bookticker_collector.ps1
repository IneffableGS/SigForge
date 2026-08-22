param(
    [string]$Root = "S:/sigforge/l1_spike",
    [string]$LogTag = "collector"
)

# Forward self-collection launcher (long-term L1 mainline).
# Starts the bookTicker collector hidden, with fresh log/pid files so that
# historical failure evidence (collector.err.log/collector.pid) is preserved.
# No credentials; keyless Binance public WS; fail-closed collector semantics.

$symbols = @(
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
    "SUIUSDT", "BCHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "UNIUSDT",
    "AVAXUSDT", "BNBUSDT", "ATOMUSDT", "DOTUSDT", "OPUSDT", "ARBUSDT",
    "APTUSDT"
)

$stamp = Get-Date -Format "yyyyMMddTHHmmssZ"
$logDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$outLog = Join-Path $logDir "$LogTag-$stamp.out.log"
$errLog = Join-Path $logDir "$LogTag-$stamp.err.log"
$pidFile = Join-Path $logDir "$LogTag-$stamp.pid"

$argList = @("-m", "sigforge.layer1_data.sources.bookticker", "run", "--root", $Root, "--symbols") + $symbols

$proc = Start-Process `
    -FilePath "python" `
    -ArgumentList $argList `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog `
    -WindowStyle Hidden `
    -PassThru

Set-Content -Path $pidFile -Value $proc.Id
Write-Output "PID=$($proc.Id)"
Write-Output "OUT=$outLog"
Write-Output "ERR=$errLog"
Write-Output "PIDFILE=$pidFile"
