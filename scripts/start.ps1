# Démarre Qdrant, le serveur MCP, l'API, le bot (si sa clé est dans .env) et l'interface. Ctrl+C arrête l'interface puis le reste.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
Set-Location $root
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw "Docker ne repond pas : demarrez Docker Desktop." }
if (-not (Test-Path 'web\dist\index.html')) {
  Push-Location web
  try { npm ci; if ($LASTEXITCODE -eq 0) { npm run build } } finally { Pop-Location }
  if (-not (Test-Path 'web\dist\index.html')) { Write-Host 'Interface React non construite : seule l interface simple sera disponible.' }
}
$started = @()
$started += Start-Process $py '-m maintidoc.mcp_server' -PassThru -NoNewWindow
$started += Start-Process $py '-m uvicorn maintidoc.api:app --host 127.0.0.1 --port 8000' -PassThru -NoNewWindow
if (Select-String -Path .env -Pattern '^MAINTIDOC_DISCORD_TOKEN=.+' -Quiet) { $started += Start-Process $py '-m maintidoc.bot' -PassThru -NoNewWindow }
Write-Host 'MaintiDoc : http://localhost:8000 (interface principale), http://localhost:8501 (interface simple)'
try { & $py -m streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false }
finally { foreach ($p in $started) { if (-not $p.HasExited) { taskkill /PID $p.Id /T /F | Out-Null } } }
