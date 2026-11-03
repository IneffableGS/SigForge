# Register the stream gap fill + gap report (every 6 hours).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_stream_gap_fill_task.ps1
#
# The task ONLY runs scripts/ops/fill_stream_gaps.py: it reads
# data/market_streams/stream_1s.db and writes data/market_streams/
# {stream_1s_fill.db, gap_report.json}. Trades are recovered from Binance REST;
# quotes cannot be and are never synthesized.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Stream-Gap-Fill"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\fill_stream_gaps_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Once -At ([datetime]::Today.AddHours(3).AddMinutes(10)) `
    -RepetitionInterval (New-TimeSpan -Hours 6)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: fill trade data into stream-collector gaps + gap report" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every 6 hours)"
Write-Host "  writes: data/market_streams/stream_1s_fill.db, data/market_streams/gap_report.json"
