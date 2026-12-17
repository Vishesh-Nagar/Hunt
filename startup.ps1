$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $BackendDir ".env.example"

if (-not (Test-Path $UvicornExe)) {
    Write-Error "Backend venv not found at $UvicornExe. Create it and run: pip install -r backend/requirements.txt"
    exit 1
}

if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Warning "Created backend\.env from .env.example. Add your GEMINI_API_KEY there."
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    try {
        npm install
    } finally {
        Pop-Location
    }
}

Write-Host "Starting Backend API -> http://127.0.0.1:8000" -ForegroundColor Green
$BackendProc = Start-Process `
    -FilePath $UvicornExe `
    -ArgumentList "app.main:app", "--reload", "--port", "8000" `
    -WorkingDirectory $BackendDir `
    -NoNewWindow `
    -PassThru

try {
    Write-Host "Starting Frontend SSR -> http://localhost:3000 (Ctrl+C to stop both)" -ForegroundColor Green
    Push-Location $FrontendDir
    npm run dev
} finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Write-Host "Stopping Backend API..." -ForegroundColor Yellow
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
