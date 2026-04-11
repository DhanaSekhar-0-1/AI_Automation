cd "D:\dhanush\bookleaf_ai_automation"
$env:PYTHONPATH = "D:\dhanush\bookleaf_ai_automation"
.venv\Scripts\Activate.ps1
Write-Host "Starting FastAPI pipeline on http://localhost:8000 ..." -ForegroundColor Green
uvicorn workflows.intake_pipeline:app --reload --host 0.0.0.0 --port 8000
