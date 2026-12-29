# MaintiDoc

Assistant documentaire pour la maintenance de pompes centrifuges et de compresseurs d'air.
Il répond en français à partir de vrais manuels, en citant le document et la page.

Il ne pilote aucune machine, ne garantit aucun diagnostic et ne remplace ni les consignes de
sécurité ni un technicien habilité.

**État : les quatre étapes sont réalisées sous forme de prototype.** Résultats et limites : `docs/rapport_final.md`. Suivi : `docs/avancement.md`.

## Installation (Windows)

Prérequis : Docker Desktop, [Ollama](https://ollama.com), [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.lock
uv pip install --python .venv\Scripts\python.exe --no-deps -e .
ollama pull bge-m3
ollama pull qwen2.5:1.5b
ollama pull qwen2.5vl:3b
.venv\Scripts\python.exe scripts\init_env.py
.venv\Scripts\python.exe scripts\download_corpus.py
docker compose up -d
.venv\Scripts\python.exe scripts\ingest.py
.venv\Scripts\python.exe scripts\extract_figures.py
.venv\Scripts\python.exe scripts\index_figures.py
.venv\Scripts\python.exe scripts\download_models.py
.venv\Scripts\python.exe scripts\index_images.py
```

`init_env.py` crée `.env` avec un secret et un mot de passe de démonstration aléatoires. Ce fichier est exclu de Git.

## Utilisation

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Ouvrir http://localhost:8000 (interface React). L'interface simple Streamlit reste sur http://localhost:8501. Le mot de passe des comptes est la valeur `MAINTIDOC_DEMO_PASSWORD` de `.env`.

| Compte fictif | Groupe | Documents visibles |
|---|---|---|
| alice | tech_pompes | Pompes |
| karim | tech_compresseurs | Compresseurs |
| sara | responsables | Tous |

Le bot Discord démarre avec le reste si `MAINTIDOC_DISCORD_TOKEN` est rempli dans `.env`. Mode d'emploi : `docs/guide_utilisateur.md`.

L'interface React est dans `web/` (Node 22 ou plus). `start.ps1` la construit si `web/dist` est absent ; après une modification :
`cd web`, puis `npm run build`. En développement : `npm run dev` (port 5173).

Avec Docker (Ollama reste sur la machine ; construire d'abord `web/dist`) : `docker compose --profile app up -d`, et `--profile bot` en plus pour Discord.

Le reranker adapté se reconstruit avec `scripts/make_pairs.py` puis `scripts/train_reranker.py`. Sans lui, MaintiDoc garde l'ordre
de la recherche vectorielle.

La documentation de l'API est sur http://localhost:8000/docs.

## Fonctionnement

1. `extract.py` lit chaque page avec PyMuPDF et passe à l'OCR local si le texte est absent ou illisible.
2. `scripts/ingest.py` découpe les pages en passages, calcule les vecteurs BGE-M3 et les range dans Qdrant.
3. `store.py` applique le filtre de groupe **dans** la requête Qdrant.
4. `rag.py` interroge le modèle avec le prompt versionné `prompts/answer_v2.yaml`.
5. `verify.py` compare la réponse aux passages cités. Une valeur ou une réponse sans preuve n'est pas affichée.

Les numéros de page sont ceux du fichier PDF, parfois décalés par rapport aux numéros imprimés.

## Tests et mesures

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\evaluate.py retrieval
.venv\Scripts\python.exe scripts\evaluate.py answers
```

Autres mesures : `scripts/compare_fusion.py` (reranker), `scripts/scenarios.py` (150 scénarios), `scripts/log_mlflow.py` (suivi).

Résultats : `docs/rapport_final.md`, avec le détail dans `docs/rapport_tests_etape1.md` et `docs/rapport_tests_etape2.md`.

## Droits sur les documents

Les PDF ne sont pas dans le dépôt, seulement leurs liens (`corpus/liste_documents.csv`). Les documents du DOE
sont librement copiables en citant la source, hors éléments de tiers. Les autres sont protégés et leur
utilisation comme « documents autorisés » reste à confirmer avec l'enseignant.
