<#
.SYNOPSIS
Run all Stage 04A-04E backend automated tests cleanly.
#>
[CmdletBinding()]
param(
    [switch]$FullRepoSuite
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyMl = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"
if (-not (Test-Path $PyMl)) { throw "Missing .venv-ml interpreter: $PyMl" }

Push-Location $RepoRoot
try {
    if ($FullRepoSuite) {
        & $PyMl -m pytest tests/ -v
    } else {
        & $PyMl -m pytest tests/test_stage04e_shield.py tests/test_stage04d_stream.py tests/test_stage04c_vault.py tests/test_stage04_backend.py -v
    }
    if ($LASTEXITCODE -ne 0) { throw "Pytest failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}

