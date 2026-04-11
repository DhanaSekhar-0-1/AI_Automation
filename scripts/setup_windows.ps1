# setup_windows.ps1
# BookLeaf AI Automation — Windows Server 2022 One-Shot Setup
# Run from project root: .\setup_windows.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot

Write-Host ""
Write-Host "=== BookLeaf AI Automation — Windows Setup ===" -ForegroundColor Green
Write-Host ""

# ── 1. Python check ──────────────────────────────────────────────────────────
try {
    $pyVer = python --version 2>&1
    Write-Host "Python: $pyVer" -ForegroundColor Cyan
} catch {
    Write-Host "ERROR: Python not found. Install from https://python.org" -ForegroundColor Red
    exit 1
}

# ── 2. Virtual environment ───────────────────────────────────────────────────
if (-Not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv .venv
}
& ".venv\Scripts\Activate.ps1"
Write-Host "Venv activated." -ForegroundColor Green

# ── 3. Install packages ──────────────────────────────────────────────────────
Write-Host "Installing Python packages (this may take 2-5 minutes)..." -ForegroundColor Yellow
pip install --upgrade pip -q
pip install `
    fastapi `
    "uvicorn[standard]" `
    httpx `
    tenacity `
    loguru `
    pydantic `
    pydantic-settings `
    pyairtable `
    google-auth `
    google-auth-oauthlib `
    google-api-python-client `
    sentence-transformers `
    numpy `
    gradio `
    rich -q

Write-Host "Packages installed." -ForegroundColor Green

# ── 4. Create __init__.py files ───────────────────────────────────────────────
$folders = @("ai", "config", "database", "integrations", "workflows", "ui", "scripts")
foreach ($folder in $folders) {
    $path = Join-Path $ProjectRoot $folder
    if (-Not (Test-Path $path)) {
        New-Item -ItemType Directory -Path $path | Out-Null
    }
    $init = Join-Path $path "__init__.py"
    if (-Not (Test-Path $init)) {
        New-Item -ItemType File -Path $init | Out-Null
        Write-Host "Created $folder\__init__.py" -ForegroundColor DarkGray
    }
}

# ── 5. .env file ─────────────────────────────────────────────────────────────
if (-Not (Test-Path ".env")) {
    Write-Host "WARNING: .env file not found!" -ForegroundColor Yellow
    Write-Host "  Copy your _env file to .env in the project root." -ForegroundColor Yellow
} else {
    Write-Host ".env found." -ForegroundColor Green
}

# ── 6. PYTHONPATH ─────────────────────────────────────────────────────────────

$currentPP = [System.Environment]::GetEnvironmentVariable("PYTHONPATH", "Machine")
if ($currentPP -ne $ProjectRoot) {
    Write-Host "Setting PYTHONPATH to $ProjectRoot ..." -ForegroundColor Yellow
    [System.Environment]::SetEnvironmentVariable("PYTHONPATH", $ProjectRoot, "Machine")
    $env:PYTHONPATH = $ProjectRoot
    Write-Host "PYTHONPATH set. Restart PowerShell for it to apply globally." -ForegroundColor Cyan
}
# ── 7. Ollama check ───────────────────────────────────────────────────────────
try {
    $ollamaVer = ollama --version 2>&1
    Write-Host "Ollama: $ollamaVer" -ForegroundColor Cyan

    $models = ollama list 2>&1
    if ($models -match "mistral") {
        Write-Host "mistral:7b-instruct already downloaded." -ForegroundColor Green
    } else {
        Write-Host "Pulling mistral:7b-instruct (~4.1 GB - please wait)..." -ForegroundColor Yellow
        ollama pull mistral:7b-instruct
        Write-Host "mistral:7b-instruct ready." -ForegroundColor Green
    }
} catch {
    Write-Host "WARNING: Ollama not found or not running." -ForegroundColor Yellow
    Write-Host "Download from https://ollama.com/download/windows" -ForegroundColor Yellow
}

# ── 8. Create startup scripts ─────────────────────────────────────────────────
$pipelineScript = @"
cd "$ProjectRoot"
`$env:PYTHONPATH = "$ProjectRoot"
.venv\Scripts\Activate.ps1
Write-Host "Starting FastAPI pipeline on http://localhost:8000 ..." -ForegroundColor Green
uvicorn workflows.intake_pipeline:app --reload --host 0.0.0.0 --port 8000
"@
Set-Content "start_pipeline.ps1" $pipelineScript

$uiScript = @"
cd "$ProjectRoot"
`$env:PYTHONPATH = "$ProjectRoot"
.venv\Scripts\Activate.ps1
Write-Host "Starting Gradio UI on http://localhost:7860 ..." -ForegroundColor Green
python ui\app.py
"@
Set-Content "start_ui.ps1" $uiScript

$healthScript = @"
cd "$ProjectRoot"
`$env:PYTHONPATH = "$ProjectRoot"
.venv\Scripts\Activate.ps1
python scripts\health_check.py
"@
Set-Content "health_check.ps1" $healthScript

Write-Host "Startup scripts created: start_pipeline.ps1, start_ui.ps1, health_check.ps1" -ForegroundColor Green

# ── Done ──────────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "=== Setup Complete ===" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Make sure .env has your Airtable API key and Base ID"
Write-Host "  2. Open a new PowerShell window and run: .\start_pipeline.ps1"
Write-Host "  3. Open another PowerShell window and run: .\start_ui.ps1"
Write-Host "  4. Open browser: http://localhost:7860"
Write-Host "  5. To check system health: .\health_check.ps1"
Write-Host ""
