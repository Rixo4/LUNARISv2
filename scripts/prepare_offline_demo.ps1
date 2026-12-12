<#
.SYNOPSIS
Prepare and checksum-verify the self-contained LUNARIS Offline Demonstration workspace.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyMl = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"
if (-not (Test-Path $PyMl)) { throw "Missing .venv-ml interpreter: $PyMl" }

Write-Host "Preparing checksummed LUNARIS offline demo workspace..." -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & $PyMl (Join-Path $PSScriptRoot "prepare_offline_demo.py")
    if ($LASTEXITCODE -ne 0) { throw "prepare_offline_demo.py failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}
Write-Host "[PASS] Offline demo bundle verified and prewarmed." -ForegroundColor Green

