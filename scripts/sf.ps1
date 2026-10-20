# SigForge ops wrapper — used by `sf status|serve|start|stop|...` (see src/sigforge/cli/sf.py)
# Direct: powershell -File scripts/sf.ps1 status

param(
    [Parameter(Position = 0)]
    [ValidateSet("status", "serve", "start", "stop", "ingest", "daily", "cron-on", "cron-off", "help")]
    [string]$Action = "help",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

function Invoke-SfCli {
    param([string[]]$CliArgs)
    # Never call `sf` here: sf.exe routes ops commands (serve, status, ...)
    # back to this script, which would recurse. Use the interpreter that
    # installed `sf` (its venv), else python on PATH.
    $python = "python"
    $sf = Get-Command sf -ErrorAction SilentlyContinue
    if ($sf) {
        $venvPython = Join-Path (Split-Path $sf.Source -Parent) "python.exe"
        if (Test-Path $venvPython) { $python = $venvPython }
    }
    & $python -m sigforge.cli.main @CliArgs
    return $LASTEXITCODE
}

function Stop-SigForgeServe {
    param([int]$Port = 8000)
    $pattern = "TCP\s+127\.0\.0\.1:${Port}\s+.*LISTENING"
    $listen = netstat -ano | Select-String $pattern
    if (-not $listen) {
        Write-Host "serve: port ${Port} not listening"
        return
    }
    $procId = [int](($listen | Select-Object -First 1).ToString() -split '\s+')[-1]
    Write-Host "Stopping serve PID $procId (port ${Port})..."
    Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
}

function Show-SfHelp {
    @"
sf ops (also: sf <command> ... passthrough)

  status    P0 gate checklist
  serve     Web UI + watch on :8000
  start     serve + Freqtrade testnet (two windows)
  stop      stop serve + Freqtrade
  ingest    fill-ingest once
  daily     daily-alpha (report + json + feishu)
  cron-on   register fill-ingest + daily-alpha tasks
  cron-off  disable those tasks

Examples:
  sf analyze BTC/USDT
  sf admin doctor --secrets
"@
}

switch ($Action) {
    "help" {
        Show-SfHelp
        exit 0
    }
    "status" {
        & "$PSScriptRoot\p0_status.ps1"
        exit $LASTEXITCODE
    }
    "serve" {
        if ($Rest.Count -gt 0) {
            exit (Invoke-SfCli (@("serve") + $Rest))
        }
        & "$PSScriptRoot\p0_serve.ps1"
        exit $LASTEXITCODE
    }
    "start" {
        & "$PSScriptRoot\p0_start.ps1"
        exit $LASTEXITCODE
    }
    "stop" {
        Stop-SigForgeServe -Port 8000
        & "$PSScriptRoot\p0_ensure_single_ft.ps1" -Fix | Out-Null
        $ft = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -match 'p0_ft_trade\.py' }
        foreach ($p in $ft) {
            Write-Host "Stopping FT PID $($p.ProcessId)..."
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        }
        Get-Process freqtrade* -ErrorAction SilentlyContinue | ForEach-Object {
            Write-Host "Stopping $($_.ProcessName) PID $($_.Id)..."
            Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        }
        Write-Host "done."
        exit 0
    }
    "ingest" {
        exit (Invoke-SfCli (@("admin", "fill-ingest") + $Rest))
    }
    "daily" {
        exit (Invoke-SfCli (@("admin", "daily-alpha") + $Rest))
    }
    "cron-on" {
        & "$PSScriptRoot\p0_register_cron_fill_ingest.ps1"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & "$PSScriptRoot\p0_register_cron_daily_alpha.ps1"
        exit $LASTEXITCODE
    }
    "cron-off" {
        foreach ($name in @("SigForge-P0-FillIngest", "SigForge-P0-DailyAlpha")) {
            $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
            if ($task) {
                Disable-ScheduledTask -TaskName $name | Out-Null
                Write-Host "Disabled $name"
            } else {
                Write-Host "Task not found: $name"
            }
        }
        exit 0
    }
    default {
        Show-SfHelp
        exit 1
    }
}
