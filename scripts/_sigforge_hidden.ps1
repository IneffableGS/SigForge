# Run the sf CLI (sigforge.cli.main) via pythonw with CREATE_NO_WINDOW (no console flash).
# Dot-source from cron scripts: . "$PSScriptRoot\_sigforge_hidden.ps1"

function Get-SigForgePythonw {
    $sigForge = Get-Command sf -ErrorAction SilentlyContinue
    if ($sigForge) {
        $pythonw = Join-Path (Split-Path $sigForge.Source -Parent) "pythonw.exe"
        if (Test-Path $pythonw) { return $pythonw }
    }
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) {
        $pythonw = Join-Path (Split-Path $py.Source -Parent) "pythonw.exe"
        if (Test-Path $pythonw) { return $pythonw }
    }
    throw "pythonw.exe not found; activate the project venv or install Python."
}

function Invoke-SigForgeHidden {
    param(
        [Parameter(Mandatory, ValueFromRemainingArguments)]
        [string[]]$SigForgeArgs,
        [switch]$CaptureOutput
    )

    $pythonw = Get-SigForgePythonw
    $allArgs = (@("-m", "sigforge.cli.main") + $SigForgeArgs) -join " "

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $pythonw
    $psi.Arguments = $allArgs
    $psi.WorkingDirectory = (Get-Location).Path
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true

    $proc = [System.Diagnostics.Process]::Start($psi)
    $stdout = $proc.StandardOutput.ReadToEnd()
    $stderr = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()

    if (-not $CaptureOutput) {
        if ($stdout.Trim()) { Write-Host $stdout.TrimEnd() }
        if ($stderr.Trim()) { Write-Host $stderr.TrimEnd() -ForegroundColor Yellow }
    }
    if ($proc.ExitCode -ne 0) {
        if ($stderr.Trim()) { Write-Error $stderr.Trim() }
        exit $proc.ExitCode
    }
    if ($CaptureOutput) { return $stdout }
}
