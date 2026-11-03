# Register the free research sources sync (Coin Metrics, DefiLlama, attention) (OI-36).
# Idempotent: re-running replaces the same named task; other tasks untouched.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_research_sources_task.ps1
#
# The task ONLY runs scripts/ops/sync_research_sources.py: Coin Metrics Community
# (BTC/ETH exchange flows, supply, MVRV; revisions logged), DefiLlama stablecoin /
# DEX / fee history, Wikipedia page views and CoinGecko trending. Data only.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Research-Sources"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\research_sources_hidden.ps1"

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot

$Triggers = @()
$Triggers += New-ScheduledTaskTrigger -Once -At ([datetime]::Now.AddMinutes(5)) `
    -RepetitionInterval (New-TimeSpan -Hours 6)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge: free research sources sync (Coin Metrics, DefiLlama, attention) (data only)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (every 6 hours, StartWhenAvailable)"
Write-Host "  writes: data/research_sources/{free_sources.db,status.json}"
