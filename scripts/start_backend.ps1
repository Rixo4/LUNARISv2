<#
.SYNOPSIS
Start LUNARIS V3.1 Backend API (foreground by default, or detached with -Background and recorded PID).
#>
[CmdletBinding()]
param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000,
    [string]$RuntimeDataDir = "",
    [switch]$Background
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyMl = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"
if (-not (Test-Path $PyMl)) { throw "Missing .venv-ml interpreter: $PyMl" }

if ($RuntimeDataDir) {
    $env:LUNARIS_RUNTIME_DATA_DIR = $RuntimeDataDir
}
$env:LUNARIS_DEPLOYMENT_PROFILE = "LOCAL_DEMO"
$env:LUNARIS_HOST = $HostAddress
$env:LUNARIS_PORT = "$Port"

$RtRoot = if ($RuntimeDataDir) { $RuntimeDataDir } else { Join-Path $RepoRoot "backend\runtime_data" }
New-Item -ItemType Directory -Force -Path $RtRoot | Out-Null
$PidFile = Join-Path $RepoRoot "backend\runtime_data\lunaris_api.pid"
$LogOut = Join-Path $RtRoot "lunaris_api.stdout.log"
$LogErr = Join-Path $RtRoot "lunaris_api.stderr.log"

$Args = @("-m", "uvicorn", "backend.main:app", "--host", $HostAddress, "--port", "$Port")

if ($Background) {
    $Proc = Start-Process -FilePath $PyMl -ArgumentList $Args -WorkingDirectory $RepoRoot -RedirectStandardOutput $LogOut -RedirectStandardError $LogErr -PassThru
    Set-Content -Path $PidFile -Value "$($Proc.Id)" -Encoding ASCII
    Write-Host "Started LUNARIS API in background (PID=$($Proc.Id)) at http://${HostAddress}:${Port}" -ForegroundColor Green
    exit 0
}

Write-Host "Starting LUNARIS API (foreground) at http://${HostAddress}:${Port}" -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & $PyMl @Args
}
finally {
    Pop-Location
}

