<#
.SYNOPSIS
Smoke-test a running LUNARIS CORE Stage 04A+04B server.
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Stop"
$Endpoints = @("/", "/health", "/ready", "/v1/models", "/v1/datasets", "/openapi.json")

foreach ($Path in $Endpoints) {
    $Url = "$BaseUrl$Path"
    $Resp = Invoke-WebRequest -Uri $Url -Method Get -UseBasicParsing -TimeoutSec 15
    if ($Resp.StatusCode -ne 200) {
        throw "Unexpected HTTP $($Resp.StatusCode) from $Url"
    }
    $Cid = $Resp.Headers["X-Correlation-ID"]
    Write-Host "[PASS] GET $Path -> 200 (X-Correlation-ID=$Cid)" -ForegroundColor Green
}

$Ready = Invoke-RestMethod -Uri "$BaseUrl/ready" -Method Get -TimeoutSec 15
if ($Ready.g1_detector_passed -or $Ready.g2_scientific_release_passed) {
    throw "Scientific gates G1/G2 must NOT be reported passed while unapproved!"
}
Write-Host "[PASS] Readiness verified (ready=$($Ready.ready), g1=$($Ready.g1_detector_passed), g2=$($Ready.g2_scientific_release_passed))" -ForegroundColor Cyan
