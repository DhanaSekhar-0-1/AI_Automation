cd ""
$env:PYTHONPATH = ""
.venv\Scripts\Activate.ps1
Write-Host "Starting Gradio UI on http://localhost:7860 ..." -ForegroundColor Green
python ui\app.py
