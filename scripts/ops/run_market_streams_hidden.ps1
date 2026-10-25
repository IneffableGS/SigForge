# Hidden launcher for run_market_streams.py (Task Scheduler safe).
# python.exe inside a hidden PowerShell console inherits that hidden console,
# so no window flashes on the desktop (same pattern as phase13_accumulate_hidden.ps1).
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$Py = $null
try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
if (-not $Py) {
    $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $fallback) { $Py = $fallback }
}
if (-not $Py) {
    Write-Host "FATAL: python not found on PATH"
    exit 127
}

# pythonw.exe has no console, so console control events (Ctrl+C, console close)
# cannot reach the collector: on 2026-10-25 it was killed five times with
# STATUS_CONTROL_C_EXIT (0xC000013A) from such an event of unknown origin,
# which neither --daemon nor Python can intercept for a console close.
$Pyw = Join-Path (Split-Path $Py) "pythonw.exe"
$Script = Join-Path $PSScriptRoot "run_market_streams.py"
if (Test-Path $Pyw) {
    $proc = Start-Process -FilePath $Pyw -ArgumentList (@("`"$Script`"", "--daemon") + $args) `
        -WorkingDirectory $Root -WindowStyle Hidden -PassThru -Wait
    exit $proc.ExitCode
}
& $Py $Script --daemon @args
exit $LASTEXITCODE
