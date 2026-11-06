# Hidden launcher for the daily run of the event strategy S4 (new-perpetual fade; CHG-2026-11-038), mainnet.
# Owner 2026-11-06 "S4 的第二阶段选乙". The trader enforces the signed scope: new entries only after the owner's
# funding confirmation, with a live monitor, fresh announcements and no stop; exits always run. Any failure is a
# P0 e-mail and no retry; two in a row write STOP_S4 (no new entries, exits still run).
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

$Script = Join-Path $Root "scripts\ops\experimental_trader.py"
& $Py $Script event-sleeve --env mainnet --confirm-live
exit $LASTEXITCODE
