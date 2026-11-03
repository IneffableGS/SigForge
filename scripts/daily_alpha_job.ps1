# Daily alpha dashboard + JSON snapshot + Feishu sample progress
# Usage: powershell -File scripts/daily_alpha_job.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

& "$PSScriptRoot\_ensure_pythonw_path.ps1" | Out-Null
wscript.exe //Nologo "$PSScriptRoot\_sigforge_launch.vbs" admin daily-alpha
