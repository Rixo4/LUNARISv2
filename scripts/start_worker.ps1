<#
.SYNOPSIS
Start an optional standalone RQ worker when running Stage 04 with `LUNARIS_QUEUE_BACKEND=redis`.
Note: In default offline mode (`LUNARIS_QUEUE_BACKEND=local`), the persistent ThreadPool worker
starts inside the FastAPI lifespan automatically.
#>
[CmdletBinding()]
param(
    [string]$RedisUrl = $(if ($env:LUNARIS_REDIS_URL) { $env:LUNARIS_REDIS_URL } else { "redis://127.0.0.1:6379/0" }),
    [string]$QueueName = $(if ($env:LUNARIS_REDIS_QUEUE_NAME) { $env:LUNARIS_REDIS_QUEUE_NAME } else { "lunaris_science" }),
    [switch]$Burst
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonExe = Join-Path $RepoRoot ".venv-ml\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Missing Python environment: $PythonExe"
}

$env:LUNARIS_QUEUE_BACKEND = "redis"
$env:LUNARIS_REDIS_URL = $RedisUrl
$env:LUNARIS_REDIS_QUEUE_NAME = $QueueName

$Args = @("-m", "rq.cli", "worker", "--url", $RedisUrl, $QueueName)
if ($Burst) {
    $Args += "--burst"
}

Write-Host "Starting LUNARIS RQ worker for queue '$QueueName' at $RedisUrl" -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & $PythonExe @Args
}
finally {
    Pop-Location
}
