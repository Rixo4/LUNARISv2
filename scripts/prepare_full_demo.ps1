<#
.SYNOPSIS
Verify assets, prepare the checksummed SQLite Apollo 17 demo workspace, and build Next.js production assets if needed.
#>
[CmdletBinding()]
param(
    [switch]$ForceBuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

& (Join-Path $PSScriptRoot "setup_full_application.ps1")
& (Join-Path $PSScriptRoot "prepare_offline_demo.ps1")

$NextBuildId = Join-Path $RepoRoot "frontend\.next\BUILD_ID"
if ($ForceBuild -or -not (Test-Path $NextBuildId)) {
    Write-Host "Building offline Next.js production bundle..." -ForegroundColor Cyan
    Push-Location (Join-Path $RepoRoot "frontend")
    try {
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Next.js production build failed." }
    }
    finally {
        Pop-Location
    }
} else {
    Write-Host "[OK] Existing production build verified ($NextBuildId). Pass -ForceBuild to rebuild." -ForegroundColor Green
}
