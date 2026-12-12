<#
.SYNOPSIS
Validate the LUNARIS V3.1 Python environments (.venv-ml + .venv-geo) and backend dependencies.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyMl = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"
$PyGeo = Join-Path $RepoRoot ".venv-geo\Scripts\python.exe"

if (-not (Test-Path $PyMl)) { throw "Missing .venv-ml interpreter: $PyMl" }
if (-not (Test-Path $PyGeo)) { throw "Missing .venv-geo interpreter: $PyGeo" }

Write-Host "Checking .venv-ml backend packages..." -ForegroundColor Cyan
& $PyMl -c "import fastapi, uvicorn, pydantic, httpx, pytest, sqlalchemy, psycopg, boto3, jwt, shapely; print('ML/Backend deps OK: fastapi=' + fastapi.__version__ + ', pydantic=' + pydantic.__version__ + ', sqlalchemy=' + sqlalchemy.__version__ + ', shapely=' + shapely.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Failed verifying .venv-ml dependencies." }

Write-Host "Checking .venv-geo spatial packages..." -ForegroundColor Cyan
& $PyGeo -c "import rasterio, pyproj; print('Geo deps OK: rasterio=' + rasterio.__version__ + ', pyproj=' + pyproj.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Failed verifying .venv-geo dependencies." }

New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "backend\runtime_data") | Out-Null
Write-Host "[PASS] LUNARIS Backend environment verified." -ForegroundColor Green
