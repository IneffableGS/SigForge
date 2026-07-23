# Native Soak — restart drill runner
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$logDir = Join-Path $Root "data\soak_testnet\ops\drills"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$log = Join-Path $logDir "runner-$stamp.log"
Write-Output "=== Native Soak Restart Drill $stamp ===" | Tee-Object -FilePath $log
python scripts\ops\restart_drill.py 2>&1 | Tee-Object -FilePath $log -Append
exit $LASTEXITCODE
