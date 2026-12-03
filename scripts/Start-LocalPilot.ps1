param([int]$DockerWaitSeconds = 90)
$ErrorActionPreference = 'Stop'
if ($DockerWaitSeconds -lt 1 -or $DockerWaitSeconds -gt 300) { throw 'Docker wait must be 1–300 seconds.' }
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    # Starting WSL and readiness of its Docker daemon can occur at different times.
    $deadline = [DateTime]::UtcNow.AddSeconds($DockerWaitSeconds)
    do {
        $version = & wsl -d Ubuntu --exec docker info --format '{{.ServerVersion}}' 2>$null
        if ($LASTEXITCODE -eq 0) { break }
        if ([DateTime]::UtcNow -ge $deadline) { throw 'Docker in Ubuntu WSL is not ready. Start the existing Docker service, then rerun this script. Windows settings were not changed.' }
        Start-Sleep -Seconds 2
    } while ($true)
    Write-Host "Docker $version is ready. Starting the existing local pilot."
    & wsl -d Ubuntu --exec env GS_WEB_PORT=8081 docker compose -f compose.yaml -f compose.gpu.yaml --profile ai up -d --no-build --wait
    if ($LASTEXITCODE -ne 0) { throw 'Compose startup failed; existing volumes are preserved.' }
    $response = Invoke-RestMethod -Uri 'http://127.0.0.1:8081/health/ready' -TimeoutSec 10
    if ($response.status -ne 'ready') { throw 'The local endpoint is not ready.' }
    Write-Host 'GoldenStock is ready: http://127.0.0.1:8081/login'
    Write-Host 'This check does not certify Windows cold boot or access before operator sign-in.'
} finally { Pop-Location }
