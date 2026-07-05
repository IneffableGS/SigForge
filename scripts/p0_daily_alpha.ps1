# P0: daily alpha dashboard + JSON snapshot + Feishu sample progress
# Usage: powershell -File scripts/p0_daily_alpha.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
wscript.exe //Nologo "$PSScriptRoot\_sigforge_launch.vbs" admin daily-alpha
