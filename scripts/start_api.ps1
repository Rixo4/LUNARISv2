<#
.SYNOPSIS
Start the LUNARIS V3.1 Stage 04A+04B (LUNARIS CORE) FastAPI server via `.venv-ml`.
#>
[CmdletBinding()]
param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000,
    [switch]$Reload
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonExe = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Missing Python environment: $PythonExe"
}

$env:LUNARIS_HOST = $HostAddress
$env:LUNARIS_PORT = "$Port"

$Args = @("-m", "uvicorn", "backend.main:app", "--host", $HostAddress, "--port", "$Port")
if ($Reload) {
    $Args += "--reload"
}

Write-Host "Starting LUNARIS CORE API at http://${HostAddress}:${Port} (docs: /docs)" -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & $PythonExe @Args
}
finally {
    Pop-Location
}
