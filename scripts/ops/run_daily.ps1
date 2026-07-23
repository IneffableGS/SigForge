# Native Soak — daily auto ops runner
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$logDir = Join-Path $Root "data\soak_testnet\ops\daily"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$log = Join-Path $logDir "runner-$stamp.log"
Write-Output "=== Native Soak Daily $stamp ===" | Tee-Object -FilePath $log
python scripts\ops\daily_check.py 2>&1 | Tee-Object -FilePath $log -Append
$code = $LASTEXITCODE
Write-Output "exit=$code" | Tee-Object -FilePath $log -Append
exit $code
