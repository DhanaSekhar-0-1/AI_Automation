cd "D:\dhanush\bookleaf_ai_automation"
$env:PYTHONPATH = "D:\dhanush\bookleaf_ai_automation"
.venv\Scripts\Activate.ps1
Write-Host "Starting Gradio UI on http://localhost:7860 ..." -ForegroundColor Green
python ui\app.py
