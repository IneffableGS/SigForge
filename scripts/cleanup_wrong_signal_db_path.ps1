# Remove stale data/data/sigforge_signals.db (wrong path from pre-fix double prefix).
# Usage: powershell -File scripts/cleanup_wrong_signal_db_path.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$wrong = "data/data/sigforge_signals.db"
$bak = "data/data/sigforge_signals.db.bak"
$correct = "data/sigforge_signals.db"

if (-not (Test-Path $wrong)) {
    Write-Host "OK: no wrong-path bridge at $wrong"
    exit 0
}

if (Test-Path $correct) {
    Write-Host "Correct bridge exists: $correct"
} else {
    Write-Host "WARN: correct bridge missing — run testnet_stack_init.ps1 first" -ForegroundColor Yellow
}

if (-not (Test-Path $bak)) {
    Copy-Item $wrong $bak -Force
    Write-Host "Backed up to $bak"
}

try {
    Remove-Item $wrong -Force
    Write-Host "Removed wrong-path bridge: $wrong" -ForegroundColor Green
    exit 0
} catch {
    Write-Host "Could not remove $wrong (file locked). Stop duplicate FT and retry." -ForegroundColor Red
    Write-Host $_.Exception.Message
    exit 1
}
