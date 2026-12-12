<#
.SYNOPSIS
Check health, readiness, models, datasets, and operational metrics of a running LUNARIS Backend.
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = "http://127.0.0.1:8000",
    [int]$WaitSeconds = 20
)

$ErrorActionPreference = "Stop"
$Deadline = (Get-Date).AddSeconds($WaitSeconds)
$Health = $null
while ((Get-Date) -lt $Deadline) {
    try {
        $Health = Invoke-RestMethod -Uri "$BaseUrl/health" -Method Get -TimeoutSec 5
        break
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if ($null -eq $Health) {
    throw "Backend did not respond at $BaseUrl/health within ${WaitSeconds}s."
}
$Ready = Invoke-RestMethod -Uri "$BaseUrl/ready" -Method Get -TimeoutSec 15
$Models = Invoke-RestMethod -Uri "$BaseUrl/v1/models" -Method Get -TimeoutSec 10
$Datasets = Invoke-RestMethod -Uri "$BaseUrl/v1/datasets" -Method Get -TimeoutSec 10
$Metrics = Invoke-RestMethod -Uri "$BaseUrl/v1/ops/metrics" -Method Get -TimeoutSec 10

Write-Host "Health: status=$($Health.status), version=$($Health.version), stage=$($Health.stage)" -ForegroundColor Green
Write-Host "Ready: ready=$($Ready.ready), cache_hit=$($Ready.readiness_cache.cache_hit), g1=$($Ready.g1_detector_passed), g2=$($Ready.g2_scientific_release_passed)" -ForegroundColor Cyan
Write-Host "Models: $($Models.Count) registered | Datasets: $($Datasets.Count) registered | ActiveJobs: $($Metrics.queue_active_jobs)" -ForegroundColor Cyan
