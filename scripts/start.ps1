# Démarre Qdrant, l'API et l'interface. Ctrl+C arrête l'interface puis l'API.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
Set-Location $root
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw "Docker ne repond pas : demarrez Docker Desktop." }
$api = Start-Process $py '-m uvicorn maintidoc.api:app --host 127.0.0.1 --port 8000' -PassThru -NoNewWindow
try { & $py -m streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false }
finally { if (-not $api.HasExited) { Stop-Process -Id $api.Id } }
