<#
.SYNOPSIS
    One-click SigForge launcher (Web/Research backend + built React UI, optional Vite dev mode).
.DESCRIPTION
    Automatically resolves .venv\Scripts\python.exe (no manual venv activation needed),
    avoids occupied ports (e.g. :8000 serve-trading or other apps on :8001/:3000),
    builds frontend/dist automatically if missing, and starts SigForge cleanly.
.EXAMPLES
    .\start.ps1                # Foreground start on first free port (usually :8002)
    .\start.ps1 -Open          # Start and auto-open browser to /ui/react/
    .\start.ps1 -Background    # Start detached in background
    .\start.ps1 -Restart       # Stop previous serve instance and start fresh
    .\start.ps1 -Dev           # Also run Vite hot-reload server proxying to backend
    .\start.ps1 -Stop          # Stop running SigForge serve backend
    .\start.ps1 -Status        # Show active SigForge endpoints
#>
param(
    [int]$Port = 0,
    [string]$BindHost = "127.0.0.1",
    [switch]$Watch,
    [switch]$Build,
    [switch]$Dev,
    [switch]$Restart,
    [switch]$Stop,
    [switch]$Status,
    [switch]$Background,
    [switch]$Open
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
Set-Location $RepoRoot

function Get-RepoPython {
    $venvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (Test-Path $venvPy) { return $venvPy }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "Python interpreter not found (.venv\Scripts\python.exe or python on PATH)."
}

function Test-PortFree {
    param([int]$CheckPort)
    try {
        $conns = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
        foreach ($ep in $conns) {
            if ($ep.Port -eq $CheckPort) { return $false }
        }
        return $true
    } catch {
        $line = netstat -ano | Select-String "TCP\s+\S+:${CheckPort}\s+.*LISTENING"
        return -not $line
    }
}

function Find-FreePort {
    param([int[]]$Candidates)
    foreach ($p in $Candidates) {
        if (Test-PortFree -CheckPort $p) { return $p }
    }
    throw "No free TCP port available in candidates: $($Candidates -join ', ')."
}

function Get-ServePidFromLock {
    $lockPath = Join-Path $RepoRoot "data\.sigforge_runtime.lock"
    if (-not (Test-Path $lockPath)) { return $null }
    try {
        $data = Get-Content $lockPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($data.runtime -eq "serve" -and $data.pid) {
            $proc = Get-Process -Id ([int]$data.pid) -ErrorAction SilentlyContinue
            if ($proc) { return [int]$data.pid }
        }
    } catch { }
    return $null
}

function Get-ListeningPortForPid {
    param([int]$TargetPid)
    try {
        $conn = Get-NetTCPConnection -OwningProcess $TargetPid -State Listen -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($conn -and $conn.LocalPort) { return [int]$conn.LocalPort }
    } catch { }
    $lines = netstat -ano | Select-String "TCP\s+\S+:(\d+)\s+.*LISTENING\s+${TargetPid}\b"
    if ($lines) {
        $m = [regex]::Match(($lines | Select-Object -First 1).ToString(), ":(\d+)\s+.*LISTENING")
        if ($m.Success) { return [int]$m.Groups[1].Value }
    }
    return $null
}

function Test-FrontendBuildStale {
    $distHtml = Join-Path $RepoRoot "frontend\dist\index.html"
    if (-not (Test-Path $distHtml)) { return $true }
    $htmlText = Get-Content $distHtml -Raw -ErrorAction SilentlyContinue
    if ($htmlText -notmatch '/ui/react/assets/') { return $true }
    $distTime = (Get-Item $distHtml).LastWriteTimeUtc
    $watchItems = @()
    $srcDir = Join-Path $RepoRoot "frontend\src"
    if (Test-Path $srcDir) {
        $watchItems += Get-ChildItem -Path $srcDir -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notmatch '\.(test|spec)\.(ts|tsx|js|jsx)$' }
    }
    foreach ($rel in @("frontend\index.html", "frontend\package.json", "frontend\vite.config.ts")) {
        $p = Join-Path $RepoRoot $rel
        if (Test-Path $p) { $watchItems += Get-Item $p }
    }
    $newest = $watchItems | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    return ($null -ne $newest -and $newest.LastWriteTimeUtc -gt $distTime)
}

function Test-ServeIsStale {
    param([int]$TargetPid, [int]$TargetPort)
    $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if (-not $proc) { return $true }
    try {
        $procStartUtc = $proc.StartTime.ToUniversalTime()
        $pySrc = Join-Path $RepoRoot "src\sigforge"
        $newestPy = Get-ChildItem -Path $pySrc -Recurse -Filter "*.py" -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
        if ($newestPy -and $newestPy.LastWriteTimeUtc -gt $procStartUtc) {
            return $true
        }
    } catch { }
    try {
        $probe = Invoke-WebRequest -Uri "http://${BindHost}:${TargetPort}/api/research/cs-mapt/workbench/catalog" -UseBasicParsing -TimeoutSec 3
        if ($probe.StatusCode -ne 200) { return $true }
    } catch {
        return $true
    }
    return $false
}

function Stop-SigForgeWeb {
    $stopped = $false
    $lockPid = Get-ServePidFromLock
    if ($lockPid) {
        Write-Host "Stopping SigForge serve PID $lockPid..."
        Stop-Process -Id $lockPid -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 400
        $stopped = $true
    }
    $escapedRoot = [regex]::Escape($RepoRoot)
    $procs = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            ($_.CommandLine -match 'sigforge\.cli\.main\s+serve(\s|$)') -or
            ($_.CommandLine -match 'launch_detached\.py' -and $_.CommandLine -match $escapedRoot)
        }
    foreach ($p in $procs) {
        Write-Host "Stopping SigForge serve PID $($p.ProcessId)..."
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        $stopped = $true
    }
    if (-not $stopped) {
        Write-Host "No running SigForge serve process found."
    }
}

if ($Stop) {
    Stop-SigForgeWeb
    exit 0
}

if ($Status) {
    $livePid = Get-ServePidFromLock
    if ($livePid) {
        $p = Get-ListeningPortForPid -TargetPid $livePid
        if ($p) {
            Write-Host "SigForge Web running (PID $livePid): http://${BindHost}:${p}/ui/react/"
        } else {
            Write-Host "SigForge Web running (PID $livePid, port unknown)."
        }
    } else {
        Write-Host "SigForge Web is not running."
    }
    $demoLock = Join-Path $RepoRoot "data\soak_demo\.sigforge_runtime.lock"
    if (Test-Path $demoLock) {
        try {
            $d = Get-Content $demoLock -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($d.pid -and (Get-Process -Id ([int]$d.pid) -ErrorAction SilentlyContinue)) {
                $dp = Get-ListeningPortForPid -TargetPid ([int]$d.pid)
                Write-Host "Trading Demo runtime running (PID $($d.pid)): port $dp"
            }
        } catch { }
    }
    exit 0
}

$Python = Get-RepoPython

# Inherit external ACL-protected owner key file path if present (never reads or prints secret)
if (-not $env:SIGFORGE_OWNER_KEY_FILE) {
    $defaultKeyFile = "C:\ProgramData\SigForge\secrets\owner_signing.key"
    if (Test-Path $defaultKeyFile) {
        $env:SIGFORGE_OWNER_KEY_FILE = $defaultKeyFile
    }
}

$needBuild = $Build -or (-not $Dev -and (Test-FrontendBuildStale))

if ($Restart) {
    Stop-SigForgeWeb
} else {
    $existingPid = Get-ServePidFromLock
    if ($existingPid) {
        $existingPort = Get-ListeningPortForPid -TargetPid $existingPid
        if ($existingPort) {
            if ($needBuild -or (Test-ServeIsStale -TargetPid $existingPid -TargetPort $existingPort)) {
                Write-Host "Detected updated code or frontend assets; refreshing SigForge Web (PID $existingPid)..." -ForegroundColor Yellow
                Stop-SigForgeWeb
            } else {
                $url = "http://${BindHost}:${existingPort}/ui/react/"
                Write-Host "SigForge is already running (PID $existingPid): $url" -ForegroundColor Green
                Write-Host "Use '.\start.ps1 -Restart' to restart with latest changes, or '.\start.ps1 -Stop' to stop."
                if ($Open) { Start-Process $url }
                exit 0
            }
        }
    }
}

if ($needBuild) {
    Write-Host "Building frontend production bundle (frontend\dist, base=/ui/react/)..." -ForegroundColor Cyan
    $prevBase = $env:SIGFORGE_BASE
    $env:SIGFORGE_BASE = "/ui/react/"
    try {
        & npm --prefix frontend run build
        if ($LASTEXITCODE -ne 0) {
            throw "Frontend build failed (exit code $LASTEXITCODE)."
        }
    } finally {
        if ($null -eq $prevBase) { Remove-Item Env:SIGFORGE_BASE -ErrorAction SilentlyContinue } else { $env:SIGFORGE_BASE = $prevBase }
    }
}

if ($Port -eq 0) {
    $Port = Find-FreePort -Candidates (@(8002, 8000) + (8003..8025))
} elseif (-not (Test-PortFree -CheckPort $Port)) {
    throw "Port $Port is already in use. Pick another port via -Port <num> or run without -Port for auto selection."
}

$cliArgs = @("-m", "sigforge.cli.main", "serve", "--host", $BindHost, "--port", "$Port")
if (-not $Watch) {
    $cliArgs += "--no-watch"
}

$backendUrl = "http://${BindHost}:${Port}"
$reactUrl = "${backendUrl}/ui/react/"

if ($Dev) {
    $fePort = Find-FreePort -Candidates (3000..3020)
    Write-Host "Starting SigForge backend on $backendUrl and Vite HMR frontend on http://127.0.0.1:${fePort} ..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath $Python -ArgumentList $cliArgs -WorkingDirectory $RepoRoot -PassThru -NoNewWindow
    try {
        for ($i = 0; $i -lt 30; $i++) {
            try {
                $resp = Invoke-WebRequest -Uri "${backendUrl}/health" -UseBasicParsing -TimeoutSec 2
                if ($resp.StatusCode -eq 200) { break }
            } catch {
                Start-Sleep -Milliseconds 400
            }
        }
        $env:SIGFORGE_API_TARGET = $backendUrl
        $devUrl = "http://127.0.0.1:${fePort}/"
        Write-Host "SigForge Dev UI ready: $devUrl (API proxy -> $backendUrl)" -ForegroundColor Green
        if ($Open) { Start-Process $devUrl }
        & npm --prefix frontend exec -- vite --port $fePort --host $BindHost
    } finally {
        if ($proc -and -not $proc.HasExited) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
    exit 0
}

if ($Background -or $Open) {
    $logDir = Join-Path $RepoRoot "data\logs"
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    $outLog = Join-Path $logDir "serve_stdout.log"
    $errLog = Join-Path $logDir "serve_stderr.log"

    $launcher = Join-Path $RepoRoot "scripts\dev\launch_detached.py"
    $spawnPid = $null
    try {
        # Primary: Win32_Process.Create spawns via WMI completely outside cmd.exe / Job Object lifetime
        $startup = ([wmiclass]"Win32_ProcessStartup").CreateInstance()
        $startup.ShowWindow = 0
        $envArg = ""
        if ($env:SIGFORGE_OWNER_KEY_FILE) {
            $envArg = "--env `"SIGFORGE_OWNER_KEY_FILE=$($env:SIGFORGE_OWNER_KEY_FILE)`" "
        }
        $argStr = ($cliArgs | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join " "
        $cmdLine = "`"$Python`" `"$launcher`" --exec-logged $envArg`"$outLog`" `"$errLog`" `"$RepoRoot`" `"$Python`" $argStr"
        $wmiRes = ([wmiclass]"Win32_Process").Create($cmdLine, $RepoRoot, $startup)
        if ($wmiRes.ReturnValue -eq 0 -and $wmiRes.ProcessId) {
            $spawnPid = [int]$wmiRes.ProcessId
        }
    } catch {
        $spawnPid = $null
    }
    if (-not $spawnPid) {
        $spawnPidRaw = & $Python $launcher $outLog $errLog $RepoRoot $Python @cliArgs
        if ($LASTEXITCODE -ne 0 -or -not $spawnPidRaw) {
            throw "Failed to spawn detached SigForge server process."
        }
        $spawnPid = [int](($spawnPidRaw | Select-Object -Last 1).ToString().Trim())
    }

    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        $alive = Get-Process -Id $spawnPid -ErrorAction SilentlyContinue
        if (-not $alive) {
            $errText = if (Test-Path $errLog) { Get-Content $errLog -Raw -ErrorAction SilentlyContinue } else { "" }
            throw "SigForge exited early (PID $spawnPid):`n$errText"
        }
        try {
            $resp = Invoke-WebRequest -Uri $reactUrl -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }
    if (-not $ready) {
        throw "SigForge did not become ready at $reactUrl within timeout. Check $errLog"
    }
    $realPid = Get-ServePidFromLock
    if (-not $realPid) { $realPid = $spawnPid }
    Write-Host "SigForge started in background (PID $realPid):" -ForegroundColor Green
    Write-Host "  React UI : $reactUrl"
    Write-Host "  API Docs : ${backendUrl}/docs"
    Write-Host "  Logs     : $outLog"
    Write-Host "  Stop cmd : .\start.ps1 -Stop"
    if ($Open) {
        Start-Process $reactUrl
    }
    exit 0
}

Write-Host "Starting SigForge (Ctrl+C to stop):" -ForegroundColor Cyan
Write-Host "  React UI : $reactUrl" -ForegroundColor Green
Write-Host "  Legacy UI: ${backendUrl}/ui/"
& $Python @cliArgs
exit $LASTEXITCODE
