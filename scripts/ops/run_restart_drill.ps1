# Native Soak — restart drill runner (hardened for Task Scheduler)
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$logDir = Join-Path $Root "data\soak_testnet_v2\ops\drills"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$log = Join-Path $logDir "runner-$stamp.log"

function Write-Log([string]$Msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Msg"
    Add-Content -Path $log -Value $line -Encoding UTF8
    Write-Output $line
}

Write-Log "=== Native Soak Restart Drill $stamp ==="
Write-Log "root=$Root cwd=$(Get-Location) user=$env:USERNAME"

$Py = $null
try { $Py = (Get-Command python -ErrorAction Stop).Source } catch { }
if (-not $Py) {
    $fallback = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $fallback) { $Py = $fallback }
}
if (-not $Py) {
    Write-Log "FATAL: python not found on PATH"
    exit 127
}
Write-Log "python=$Py"

& $Py "scripts\ops\restart_drill.py" 2>&1 | ForEach-Object {
    $s = "$_"
    Add-Content -Path $log -Value $s -Encoding UTF8
    Write-Output $s
}
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 1 }
Write-Log "exit=$code"
exit $code
