<#
.SYNOPSIS
Stop ONLY the LUNARIS Backend process recorded by start_backend.ps1 -Background.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PidFile = Join-Path $RepoRoot "backend\runtime_data\lunaris_api.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "No recorded backend PID file at $PidFile; nothing to stop." -ForegroundColor Yellow
    exit 0
}

$TargetPid = (Get-Content -Path $PidFile -Raw).Trim()
if ($TargetPid -match "^\d+$") {
    $Proc = Get-Process -Id ([int]$TargetPid) -ErrorAction SilentlyContinue
    if ($null -ne $Proc) {
        Stop-Process -Id $Proc.Id -Force
        Write-Host "Stopped LUNARIS Backend PID=$($Proc.Id)." -ForegroundColor Green
    } else {
        Write-Host "Recorded PID $TargetPid is already stopped." -ForegroundColor Yellow
    }
}
Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue

