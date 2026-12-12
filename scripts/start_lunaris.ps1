<#
.SYNOPSIS
One-command offline startup for LUNARIS V3.1 (Backend API + Frontend Production Server).
Detects port conflicts safely and records dedicated LUNARIS PIDs without disturbing unrelated processes.
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000,
    [switch]$ForceRebuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Assert-PortFree {
    param([int]$Port, [string]$ServiceName)
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($null -ne $listener) {
        $pids = ($listener | Select-Object -ExpandProperty OwningProcess -Unique) -join ", "
        throw "Port $Port required for $ServiceName is already in use by PID(s) [$pids]. Stop existing services via scripts\stop_lunaris.ps1 or free port $Port."
    }
}

Assert-PortFree -Port $BackendPort -ServiceName "LUNARIS Backend API"
Assert-PortFree -Port $FrontendPort -ServiceName "LUNARIS Frontend UI"

& (Join-Path $PSScriptRoot "prepare_full_demo.ps1") -ForceBuild:$ForceRebuild
& (Join-Path $PSScriptRoot "start_offline_demo.ps1") -Port $BackendPort -Background
& (Join-Path $PSScriptRoot "check_services.ps1") -BaseUrl "http://127.0.0.1:$BackendPort" -WaitSeconds 30

$RuntimeDir = Join-Path $RepoRoot "backend\runtime_data"
New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
$FePidFile = Join-Path $RuntimeDir "lunaris_frontend.pid"
$FeOutLog = Join-Path $RuntimeDir "lunaris_frontend.stdout.log"
$FeErrLog = Join-Path $RuntimeDir "lunaris_frontend.stderr.log"

$FrontendDir = Join-Path $RepoRoot "frontend"
$FeProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "start", "--", "-p", "$FrontendPort" `
    -WorkingDirectory $FrontendDir `
    -RedirectStandardOutput $FeOutLog `
    -RedirectStandardError $FeErrLog `
    -WindowStyle Hidden `
    -PassThru

Set-Content -Path $FePidFile -Value $FeProc.Id -Encoding Ascii
Write-Host "Started LUNARIS Frontend PID=$($FeProc.Id) at http://127.0.0.1:$FrontendPort" -ForegroundColor Green

& (Join-Path $PSScriptRoot "check_lunaris.ps1") -BackendPort $BackendPort -FrontendPort $FrontendPort

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " LUNARIS V3.1 FINALS WORKSTATION READY (OFFLINE)" -ForegroundColor Cyan
Write-Host "  Frontend UI : http://127.0.0.1:$FrontendPort" -ForegroundColor White
Write-Host "  Workspace   : http://127.0.0.1:$FrontendPort/workspace?demo=apollo17" -ForegroundColor White
Write-Host "  Backend API : http://127.0.0.1:$BackendPort/docs" -ForegroundColor White
Write-Host "  Stop All    : powershell -File scripts\stop_lunaris.ps1" -ForegroundColor Gray
Write-Host "==========================================================" -ForegroundColor Cyan
