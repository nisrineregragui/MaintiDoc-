# Démarre Qdrant, le serveur de modèles, l'API et l'interface. Ctrl+C arrête l'interface puis le reste.
# Option -CudaOllama : utiliser le serveur Ollama habituel (port 11434) au lieu du serveur Vulkan.
param([switch]$CudaOllama)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
Set-Location $root
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw "Docker ne repond pas : demarrez Docker Desktop." }
$started = @()
if (-not $CudaOllama) {
    $env:MAINTIDOC_OLLAMA_URL = 'http://127.0.0.1:11435'
    if (-not (Get-NetTCPConnection -LocalPort 11435 -State Listen -ErrorAction SilentlyContinue)) {
        $started += Start-Process powershell "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\ollama_gpu.ps1`"" -PassThru -WindowStyle Hidden
    }
}
$started += Start-Process $py '-m uvicorn maintidoc.api:app --host 127.0.0.1 --port 8000' -PassThru -NoNewWindow
try { & $py -m streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false }
finally { foreach ($p in $started) { if (-not $p.HasExited) { taskkill /PID $p.Id /T /F | Out-Null } } }
