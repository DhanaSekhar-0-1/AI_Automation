$LOG_FILE = "requests_log.txt"

Write-Host "Starting server..."

while ($true) {
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

    Write-Host "[$timestamp] Starting FastAPI..."

    try {
		$ErrorActionPreference = "SilentlyContinue"
        uvicorn workflows.intake_pipeline:app --reload *>&1 |
        Tee-Object -FilePath $LOG_FILE -Append
    }
    catch {
        Write-Host "Ignored non-critical logging issue"
    }

    Start-Sleep -Seconds 2
}