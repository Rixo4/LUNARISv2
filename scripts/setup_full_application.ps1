<#
.SYNOPSIS
Verify offline readiness of Python environments, backend dependencies, frontend packages, Cesium assets, EXP-C weights, and Apollo 17 imagery.
Does not silently download assets or install unpinned packages during offline startup.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$RequiredPaths = @(
    @{ Name = ".venv-ml Python"; Path = ".venv-ml\Scripts\python.exe" },
    @{ Name = ".venv-geo Python"; Path = ".venv-geo\Scripts\python.exe" },
    @{ Name = "Node frontend packages"; Path = "frontend\node_modules\next\package.json" },
    @{ Name = "EXP-C best.pt checkpoint"; Path = "runs\stage02b\EXP-C_yolo26s-seg_20261208T133624Z\stage2_manual\weights\best.pt" },
    @{ Name = "Apollo 17 orthomosaic"; Path = "scientific_data\sample_regions\apollo17\imagery\orthomosaic.tif" },
    @{ Name = "Apollo 17 DEM"; Path = "scientific_data\sample_regions\apollo17\terrain\dem.tif" },
    @{ Name = "Apollo 17 coverage mask"; Path = "scientific_data\sample_regions\apollo17\masks\coverage.tif" },
    @{ Name = "Apollo 17 cached catalogue"; Path = "science\reports\apollo17_photometry_v1\boulder_catalogue_stage03e.json" }
)

foreach ($item in $RequiredPaths) {
    $full = Join-Path $RepoRoot $item.Path
    if (-not (Test-Path $full)) {
        throw "Missing required offline asset [$($item.Name)]: $full`nRun setup instructions in docs/stage05/FRONTEND_STARTUP_GUIDE.md before starting offline."
    }
    Write-Host "[OK] $($item.Name): $($item.Path)" -ForegroundColor Green
}

# Verify backend imports cleanly
$PyMl = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"
& $PyMl -c "import fastapi, uvicorn, pydantic, ultralytics, torch, shapely; print('backend_deps=OK')"
if ($LASTEXITCODE -ne 0) { throw "Backend Python dependency check failed in .venv-ml." }

$PyGeo = Join-Path $RepoRoot ".venv-geo\Scripts\python.exe"
& $PyGeo -c "import rasterio, pyproj; print('geo_deps=OK')"
if ($LASTEXITCODE -ne 0) { throw "Geospatial Python dependency check failed in .venv-geo." }

# Sync Cesium static bundle locally (offline node copy from node_modules/cesium)
Push-Location (Join-Path $RepoRoot "frontend")
try {
    node scripts\sync-cesium-assets.mjs
    if ($LASTEXITCODE -ne 0) { throw "Failed to sync local Cesium assets." }
}
finally {
    Pop-Location
}
Write-Host "[PASS] All offline runtime prerequisites verified." -ForegroundColor Cyan
