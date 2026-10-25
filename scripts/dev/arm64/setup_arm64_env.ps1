# Rebuild the ARM64 research environment (OI-24, docs/ops/arm64-research-env.md).
#   powershell -ExecutionPolicy Bypass -File scripts/dev/arm64/setup_arm64_env.ps1 [-Python S:\Python\Python312-arm64\python.exe] [-Venv .venv-arm64]
#
# Needs Visual Studio Build Tools with the "MSVC ARM64" component (lightgbm and
# zlib-ng are built from source). chromadb (grpcio) and pyarrow cannot be
# installed on Windows ARM64 and are left out. Research / computation only:
# never the order path, the trading runtime or the stream collectors.
param(
    [string]$Python = "S:\Python\Python312-arm64\python.exe",
    [string]$Venv = ".venv-arm64"
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
Set-Location $Root
$Constraints = Join-Path $PSScriptRoot "constraints.txt"

$machine = & $Python -c "import platform; print(platform.machine())"
if ($machine -ne "ARM64") { throw "not an ARM64 interpreter: $Python ($machine)" }

& $Python -m venv $Venv
$Py = Join-Path $Root "$Venv\Scripts\python.exe"
# cmake / setuptools-scm must be visible to the non-isolated zlib-ng build.
$env:PATH = (Join-Path $Root "$Venv\Scripts") + ";" + $env:PATH

function Invoke-Pip { & $Py -m pip @args; if ($LASTEXITCODE -ne 0) { throw "pip $args failed ($LASTEXITCODE)" } }

Invoke-Pip install --upgrade pip "setuptools>=77" "setuptools-scm>=8" wheel cmake ninja
Invoke-Pip install --no-build-isolation -c $Constraints "zlib-ng==1.0.0"

# Requirements of the CI extras (+ openai, which the LLM steps import), minus
# the packages Windows ARM64 cannot install.
$Reqs = Join-Path $env:TEMP "sigforge_arm64_requirements.txt"
& $Py -c @"
import tomllib
from packaging.requirements import Requirement
project = tomllib.load(open('pyproject.toml', 'rb'))['project']
reqs = list(project['dependencies'])
for extra in ('dev', 'api', 'news', 'prediction'):
    reqs += project['optional-dependencies'].get(extra, [])
reqs.append('openai')
skip = {'chromadb', 'pyarrow'}
keep = [r for r in reqs if Requirement(r).name.lower() not in skip and (not Requirement(r).marker or Requirement(r).marker.evaluate())]
open(r'$Reqs', 'w', encoding='utf-8').write('\n'.join(keep) + '\n')
"@
Invoke-Pip install -c $Constraints -r $Reqs
Invoke-Pip install --no-deps -e .

& $Py -c "import platform, sigforge, ccxt, lightgbm, numpy; print('ok', platform.machine(), 'ccxt', ccxt.__version__, 'lightgbm', lightgbm.__version__, 'numpy', numpy.__version__)"
Write-Host "ARM64 research environment ready: $Venv (research / computation only)"
