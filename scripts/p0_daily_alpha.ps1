# P0: daily alpha dashboard + sample progress (Feishu optional)
# Usage: powershell -File scripts/p0_daily_alpha.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "[daily] alpha-report"
sig-forge admin alpha-report

Write-Host "[daily] alpha-report json snapshot"
$stamp = Get-Date -Format "yyyy-MM-dd"
$outDir = "data/ops"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
sig-forge admin alpha-report --json | Out-File -Encoding utf8 "$outDir/alpha-report-$stamp.json"

Write-Host "[daily] feishu sample progress"
sig-forge admin alpha-report --push-feishu

Write-Host "done."
