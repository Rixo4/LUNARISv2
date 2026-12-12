<#
.SYNOPSIS
Stop ONLY LUNARIS-recorded Backend and Frontend processes without terminating unrelated tasks.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

& (Join-Path $PSScriptRoot "stop_services.ps1")

$FePidFile = Join-Path $RepoRoot "backend\runtime_data\lunaris_frontend.pid"
if (Test-Path $FePidFile) {
    $TargetPid = (Get-Content -Path $FePidFile -Raw).Trim()
    if ($TargetPid -match "^\d+$") {
        # Kill child node process tree spawned by npm.cmd cleanly using taskkill /T
        $proc = Get-Process -Id ([int]$TargetPid) -ErrorAction SilentlyContinue
        if ($null -ne $proc) {
            cmd /c "taskkill /PID $TargetPid /T /F >nul 2>&1" | Out-Null
            Write-Host "Stopped LUNARIS Frontend tree (PID=$TargetPid)." -ForegroundColor Green
        } else {
            Write-Host "Recorded frontend PID $TargetPid already stopped." -ForegroundColor Yellow
        }
    }
    Remove-Item -Path $FePidFile -Force -ErrorAction SilentlyContinue
} else {
    Write-Host "No recorded frontend PID file at $FePidFile." -ForegroundColor Yellow
}
