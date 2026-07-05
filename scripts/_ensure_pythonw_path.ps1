# Resolve pythonw.exe for hidden scheduled tasks (writes scripts/.pythonw_path).
$ErrorActionPreference = "Stop"
$OutFile = Join-Path $PSScriptRoot ".pythonw_path"

function Find-Pythonw {
    $sigForge = Get-Command sig-forge -ErrorAction SilentlyContinue
    if ($sigForge) {
        $pythonw = Join-Path (Split-Path $sigForge.Source -Parent) "pythonw.exe"
        if (Test-Path $pythonw) { return (Resolve-Path $pythonw).Path }
    }
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) {
        $pythonw = Join-Path (Split-Path $py.Source -Parent) "pythonw.exe"
        if (Test-Path $pythonw) { return (Resolve-Path $pythonw).Path }
    }
    throw "pythonw.exe not found; activate the project venv or install Python."
}

$pythonw = Find-Pythonw
Set-Content -Path $OutFile -Value $pythonw -Encoding ASCII -NoNewline
Write-Host "pythonw: $pythonw"
