# Run from the repository root in PowerShell 7 with an authorized gcloud account.
# Only the response and non-secret request metadata are saved.
$ErrorActionPreference = 'Stop'
$url = 'https://wayfind-api-ploiejf4oq-uc.a.run.app/api/search'
$body = '{"query":"corporate finance and valuation","top_k":3}'
$requestId = 'ms3-deliverables-' + [guid]::NewGuid().ToString('N')
$token = (& gcloud auth print-identity-token) -join ''
if ($LASTEXITCODE -ne 0 -or -not $token) { throw 'Could not obtain an identity token.' }
try {
    $response = Invoke-WebRequest -Uri $url -Method Post -ContentType 'application/json' -Headers @{Authorization="Bearer $token"; 'X-Request-ID'=$requestId} -Body $body -MaximumRedirection 0
} finally { Remove-Variable token -ErrorAction SilentlyContinue }
$result = $response.Content | ConvertFrom-Json
if ($response.StatusCode -ne 200 -or $result.model_version -ne 'linear-ms3-labels-v0.2-641ab3db15' -or $result.ranking_mode -ne 'reranked' -or $result.results.Count -ne 3) { throw 'Unexpected response.' }
$out = Join-Path $PSScriptRoot 'response.json'
$record = [ordered]@{recorded_at_utc=[DateTime]::UtcNow.ToString('o'); url=$url; method='POST'; request=($body | ConvertFrom-Json); request_id=$requestId; response_request_id=($response.Headers['X-Request-ID'] -join ''); status=[int]$response.StatusCode; response=$result}
$record | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 $out
Write-Host 'WayFind MS3 - live authenticated Cloud Run request'
Write-Host ('UTC: ' + $record.recorded_at_utc)
Write-Host ('POST ' + $url)
Write-Host ('Body: ' + $body)
Write-Host 'Authorization: Bearer [not displayed or saved]'
Write-Host ('HTTP ' + $response.StatusCode)
Write-Host ('X-Request-ID: ' + $record.response_request_id)
Write-Host 'Response excerpt (full response saved in response.json):'
[ordered]@{model_version=$result.model_version; dataset_version=$result.dataset_version; ranking_mode=$result.ranking_mode; results=@($result.results | ForEach-Object { [ordered]@{course_id=$_.course_id; title=$_.title; school=$_.school} })} | ConvertTo-Json -Depth 6
