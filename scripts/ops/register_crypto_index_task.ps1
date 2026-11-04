# Register the daily refresh of the crypto 20 index (CHG-2026-11-013). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_crypto_index_task.ps1
#
# Daily at 08:10 local (00:10 UTC, minutes after a month rollover). Each run executes
# scripts/research/build_crypto_index.py (Binance public data, cached and resumable) and
# scripts/research/build_index_panels.py. Every collector and the /api display tiers read
# data/universe/binance_index20_v1.json for the month in force and fail closed without it,
# so this task must run on the first day of every month. Its status file
# data/research/crypto_index/status.json is watched by the data-source health matrix
# (stale after 26 h, alerting). Nothing touches signals, sizing or trading.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Crypto-Index"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\crypto_index_hidden.ps1"
$Start = Get-Date "2026-11-05T08:10:00"

# conhost --headless gives powershell.exe no visible console; powershell.exe must stay the
# first argument after --headless (0x80070002 otherwise).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $Start

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 60) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge CHG-2026-11-013: daily crypto 20 index contract and index panels (research data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (daily 08:10 local from 2026-11-05)"
Write-Host "  writes: data/universe/binance_index20_v1.json, data/research/crypto_index/{daily_bars.db, status.json, factor_panel_index20_*.db}"
