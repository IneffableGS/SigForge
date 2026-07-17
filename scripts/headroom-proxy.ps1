# Headroom proxy + Cursor setup for SigForge (Windows).
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts/headroom-proxy.ps1 status
#   powershell -ExecutionPolicy Bypass -File scripts/headroom-proxy.ps1 start
#   powershell -ExecutionPolicy Bypass -File scripts/headroom-proxy.ps1 stop
#   powershell -ExecutionPolicy Bypass -File scripts/headroom-proxy.ps1 setup-cursor
#   powershell -ExecutionPolicy Bypass -File scripts/headroom-proxy.ps1 doctor

param(
    [Parameter(Position = 0)]
    [ValidateSet("status", "start", "stop", "setup-cursor", "doctor")]
    [string]$Action = "status",
    [int]$Port = 8787
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Get-HeadroomCommand {
    $cmd = Get-Command headroom -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "headroom not found. Install: pip install `"headroom-ai[all]`" `"litellm>=1.86.2,<1.92`""
}

function Get-ProxyListenerPid {
    param([int]$ListenPort)
    $line = netstat -ano | Select-String "TCP\s+127\.0\.0\.1:${ListenPort}\s+.*LISTENING" | Select-Object -First 1
    if (-not $line) { return $null }
    return [int]($line.ToString() -split '\s+')[-1]
}

function Test-HeadroomHealth {
    param([int]$ListenPort)
    try {
        $live = Invoke-WebRequest -Uri "http://127.0.0.1:${ListenPort}/livez" -UseBasicParsing -TimeoutSec 5
        return ($live.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Show-CursorConfig {
    param([int]$ListenPort)
    Write-Host ""
    Write-Host "Cursor Base URL (Settings > Models > Override Base URL):"
    Write-Host "  OpenAI:    http://127.0.0.1:${ListenPort}/p/SigForge/v1"
    Write-Host "  Anthropic: http://127.0.0.1:${ListenPort}/p/SigForge"
    Write-Host "  Dashboard: http://127.0.0.1:${ListenPort}/dashboard"
    Write-Host ""
}

function Ensure-Prerequisites {
    New-Item -ItemType Directory -Force -Path (Join-Path $env:USERPROFILE ".claude") | Out-Null
    $rtk = Join-Path $env:USERPROFILE ".headroom\bin\rtk.exe"
    if (Test-Path $rtk) {
        & $rtk init -g --agent cursor 2>&1 | Out-Null
    }
}

function Start-HeadroomProxy {
    param([int]$ListenPort)
    $existing = Get-ProxyListenerPid -ListenPort $ListenPort
    if ($existing -and (Test-HeadroomHealth -ListenPort $ListenPort)) {
        Write-Host "proxy: already running (PID $existing, port $ListenPort)"
        return $existing
    }
    if ($existing) {
        Stop-Process -Id $existing -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 1
    }

    $headroom = Get-HeadroomCommand
    $logDir = Join-Path $env:USERPROFILE ".headroom\logs"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $logFile = Join-Path $logDir "proxy-script.log"

    $proc = Start-Process -FilePath $headroom `
        -ArgumentList @("proxy", "--port", "$ListenPort") `
        -WorkingDirectory (Get-Location).Path `
        -WindowStyle Hidden `
        -RedirectStandardOutput $logFile `
        -RedirectStandardError $logFile `
        -PassThru

    foreach ($i in 1..30) {
        Start-Sleep -Seconds 1
        if (Test-HeadroomHealth -ListenPort $ListenPort) {
            $proxyPid = Get-ProxyListenerPid -ListenPort $ListenPort
            Write-Host "proxy: started (PID $proxyPid, port $ListenPort)"
            return $proxyPid
        }
    }

    if ($proc.HasExited) {
        throw "proxy failed to start (exit $($proc.ExitCode)). See $logFile"
    }
    throw "proxy did not become healthy within 30s. See $logFile"
}

function Stop-HeadroomProxy {
    param([int]$ListenPort)
    $proxyPid = Get-ProxyListenerPid -ListenPort $ListenPort
    if (-not $proxyPid) {
        Write-Host "proxy: not listening on port $ListenPort"
        return
    }
    Stop-Process -Id $proxyPid -Force -ErrorAction SilentlyContinue
    Write-Host "proxy: stopped (PID $proxyPid)"
}

function Invoke-SetupCursor {
    param([int]$ListenPort)
    Ensure-Prerequisites
    Start-HeadroomProxy -ListenPort $ListenPort | Out-Null

    $headroom = Get-HeadroomCommand
    $job = Start-Job -ScriptBlock {
        param($Exe, $Root, $ListenPort)
        Set-Location $Root
        & $Exe wrap cursor --no-proxy --port $ListenPort 2>&1
    } -ArgumentList $headroom, (Get-Location).Path, $ListenPort

    $deadline = (Get-Date).AddSeconds(25)
    $output = @()
    while ((Get-Date) -lt $deadline) {
        Receive-Job $job | ForEach-Object { $output += "$_"; Write-Host $_ }
        $text = ($output -join "`n")
        if ($text -match "rtk hook registered") { break }
        if ($job.State -eq "Completed") { break }
        Start-Sleep -Milliseconds 500
    }
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue

    $joined = ($output -join "`n")
    if ($joined -notmatch "rtk hook registered") {
        throw "setup-cursor did not finish rtk registration; run headroom wrap cursor --no-proxy manually"
    }

    Write-Host ""
    Write-Host "setup-cursor: OK (proxy running, rtk hook registered)"
    Show-CursorConfig -ListenPort $ListenPort
}

switch ($Action) {
    "status" {
        $proxyPid = Get-ProxyListenerPid -ListenPort $Port
        if ($proxyPid -and (Test-HeadroomHealth -ListenPort $Port)) {
            Write-Host "proxy: healthy on http://127.0.0.1:$Port (PID $proxyPid)"
            Show-CursorConfig -ListenPort $Port
        } elseif ($proxyPid) {
            Write-Host "proxy: PID $proxyPid listens but /livez failed"
            exit 1
        } else {
            Write-Host "proxy: not running on port $Port"
            exit 1
        }
    }
    "start" {
        Start-HeadroomProxy -ListenPort $Port | Out-Null
        Show-CursorConfig -ListenPort $Port
    }
    "stop" {
        Stop-HeadroomProxy -ListenPort $Port
    }
    "setup-cursor" {
        Invoke-SetupCursor -ListenPort $Port
    }
    "doctor" {
        & (Get-HeadroomCommand) doctor
        exit $LASTEXITCODE
    }
}
