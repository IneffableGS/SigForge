# Register the OI-27 LLM-component A/B (HG-OPEN-1025). Idempotent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ops/register_llm_ab_task.ps1
#
# Twice a day (08:10 / 20:10 local): with the 12 h horizon the two runs tile the
# day, so pairs from the same symbol do not overlap. Stops after 2026-11-25
# (~60 runs x 2 symbols = ~120 pairs). Each run makes the deep profile's LLM
# calls for BTC and ETH; it writes only under data/research/llm_ab/.

$ErrorActionPreference = "Stop"
$TaskName = "SigForge-LLM-AB"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Launcher = Join-Path $RepoRoot "scripts\ops\llm_ab_hidden.ps1"
$End = (Get-Date "2026-11-25T23:59:59").ToString("s")

# conhost --headless gives powershell.exe no visible console (a scheduled powershell.exe
# flashes a window every run even with -WindowStyle Hidden). powershell.exe must stay the
# first argument after --headless: without it conhost has nothing to start (0x80070002).
$Action = New-ScheduledTaskAction `
    -Execute "conhost.exe" `
    -Argument ('--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Launcher) `
    -WorkingDirectory $RepoRoot
$Morning = New-ScheduledTaskTrigger -Daily -At "08:10"
$Evening = New-ScheduledTaskTrigger -Daily -At "20:10"
foreach ($t in @($Morning, $Evening)) { $t.EndBoundary = $End }

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew `
    -Hidden

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($Morning, $Evening) -Settings $Settings `
    -Principal $Principal `
    -Description "SigForge OI-27: prospective A/B of the analyze LLM components (research only, until 2026-11-25)" `
    | Out-Null

Write-Host "Registered scheduled task: $TaskName (08:10 / 20:10 daily, until $End)"
Write-Host "  writes: data/research/llm_ab/{records.jsonl, report.json, runs.log}"
