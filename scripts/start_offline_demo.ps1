<#
.SYNOPSIS
Prepare and launch the LUNARIS V3.1 Offline Apollo 17 Demo Server on 127.0.0.1:8000.
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$Background
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DemoDir = Join-Path $RepoRoot "backend\runtime_data\offline_demo"
$env:LUNARIS_SQLITE_DB_PATH = Join-Path $DemoDir "lunaris_core.sqlite3"
if (-not $env:LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN) {
    $env:LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN = "1200"
}

& (Join-Path $PSScriptRoot "prepare_offline_demo.ps1")
& (Join-Path $PSScriptRoot "start_backend.ps1") -HostAddress "127.0.0.1" -Port $Port -RuntimeDataDir $DemoDir -Background:$Background

