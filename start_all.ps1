# Starts the backend + tracker in two new windows and opens the dashboard.
# Usage:  .\start_all.ps1                     (USB aquarium camera, found by its name "4K Webcam")
#         .\start_all.ps1 -Source demo        (simulated fish)
#         .\start_all.ps1 -Source "Other Cam" (another camera name, or a number like 0)
#         .\start_all.ps1 -Car                (also start car_bridge.py: the fish drives the omni car)
param([string]$Source = "4K Webcam", [switch]$Car)

$root = $PSScriptRoot
$py = Join-Path $root "venv\Scripts\python.exe"

if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    Write-Host "Building dashboard (first run)..."
    Push-Location (Join-Path $root "frontend"); npm install; npm run build; Pop-Location
}

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; & '$py' -m uvicorn main:app --host 0.0.0.0 --port 8000"
Start-Sleep -Seconds 3
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\tracker'; & '$py' tracker.py --source '$Source'"
if ($Car) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\car'; & '$py' car_bridge.py"
}
Start-Sleep -Seconds 3
Start-Process "http://localhost:8000"
