<#
.SYNOPSIS
Verify live health and HTTP readiness of both LUNARIS Backend (port 8000) and Frontend (port 3000).
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000,
    [int]$WaitSeconds = 25
)

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "check_services.ps1") -BaseUrl "http://127.0.0.1:$BackendPort" -WaitSeconds $WaitSeconds

$Deadline = (Get-Date).AddSeconds($WaitSeconds)
$FeCode = $null
while ((Get-Date) -lt $Deadline) {
    try {
        $resp = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$FrontendPort" -TimeoutSec 5
        if ($resp.StatusCode -eq 200) {
            $FeCode = $resp.StatusCode
            break
        }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if ($null -eq $FeCode) {
    throw "LUNARIS Frontend did not respond HTTP 200 at http://127.0.0.1:$FrontendPort within ${WaitSeconds}s."
}
$WsResp = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$FrontendPort/workspace" -TimeoutSec 5
Write-Host "Frontend Entry: HTTP $FeCode | Workspace: HTTP $($WsResp.StatusCode)" -ForegroundColor Green
