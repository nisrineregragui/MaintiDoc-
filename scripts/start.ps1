# Démarre Qdrant, le serveur MCP, l'API, le bot (si sa clé est dans .env) et l'interface. Ctrl+C arrête l'interface puis le reste.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
Set-Location $root
docker compose up -d
if ($LASTEXITCODE -ne 0) { throw "Docker ne repond pas : demarrez Docker Desktop." }
$started = @()
$started += Start-Process $py '-m maintidoc.mcp_server' -PassThru -NoNewWindow
$started += Start-Process $py '-m uvicorn maintidoc.api:app --host 127.0.0.1 --port 8000' -PassThru -NoNewWindow
if (Select-String -Path .env -Pattern '^MAINTIDOC_DISCORD_TOKEN=.+' -Quiet) { $started += Start-Process $py '-m maintidoc.bot' -PassThru -NoNewWindow }
try { & $py -m streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false }
finally { foreach ($p in $started) { if (-not $p.HasExited) { taskkill /PID $p.Id /T /F | Out-Null } } }
