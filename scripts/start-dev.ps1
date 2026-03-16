$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$pythonExe = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    throw "Missing virtual environment Python at $pythonExe"
}

Write-Host "Starting backend in a new terminal..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; & '$pythonExe' -m uvicorn api:app --host 127.0.0.1 --port 8000"

$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try {
        $response = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8000/health" -TimeoutSec 2
        if ($response.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    } catch {
    }
}

if (-not $healthy) {
    throw "Backend did not become healthy at http://127.0.0.1:8000/health"
}

Write-Host "Backend is healthy. Starting frontend in a new terminal..."
$frontendDir = Join-Path $root "frontend"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$frontendDir'; npm run dev -- --host 127.0.0.1 --port 5173"

Write-Host "Done. Open http://127.0.0.1:5173"
