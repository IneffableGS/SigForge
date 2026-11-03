# Register the supervised Binance stream collector (bookTicker / aggTrade per
# second + all-market liquidations). Idempotent: replaces the same named task.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_market_streams_task.ps1
#
# Supervision: the task starts at logon and every 5 minutes. The collector holds
# a single-instance lock, so a start while it is alive exits at once; after the
# host slept or the process died (fatal stale stream => exit 3), the next trigger
# restarts it. It writes only under data/market_streams/.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Market-Streams"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\run_market_streams_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Repeat = New-ScheduledTaskTrigger -Once -At ([datetime]::Now.AddMinutes(1)) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)
$AtLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew `
    -Priority 4 `
    -Hidden
# Priority 4 = normal. The task default (7) runs the collector BelowNormal, and on
# 2026-10-25 concurrent normal-priority research jobs starved it: the event loop
# stayed "Ready" for minutes, the book stream dropped and handshakes timed out.

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($Repeat, $AtLogon) -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge P0: supervised Binance USDT-M stream collector (per-second book/trades + liquidations)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (at logon + every 5 minutes, single instance)"
Write-Host "  writes: data/market_streams/{stream_1s.db, liquidations.db, heartbeat.json, runs.ndjson}"
