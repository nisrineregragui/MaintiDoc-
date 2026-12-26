# MaintiDoc

Assistant documentaire pour la maintenance de pompes centrifuges et de compresseurs d'air.
Il répond en français à partir de vrais manuels, en citant le document et la page.

Il ne pilote aucune machine, ne garantit aucun diagnostic et ne remplace ni les consignes de
sécurité ni un technicien habilité.

**État : étape 1 (V1, assistant textuel) en cours**, voir `docs/avancement.md`. Les photos, l'agent, les tickets et le bot viendront ensuite.

## Installation (Windows)

Prérequis : Docker Desktop, [Ollama](https://ollama.com), [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.lock
uv pip install --python .venv\Scripts\python.exe --no-deps -e .
ollama pull bge-m3
ollama pull qwen2.5vl:3b
.venv\Scripts\python.exe scripts\init_env.py
.venv\Scripts\python.exe scripts\download_corpus.py
docker compose up -d
.venv\Scripts\python.exe scripts\ingest.py
```

`init_env.py` crée `.env` avec un secret et un mot de passe de démonstration aléatoires. Ce fichier est exclu de Git.

## Utilisation

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Ouvrir http://localhost:8501. Le mot de passe des comptes est la valeur `MAINTIDOC_DEMO_PASSWORD` de `.env`.

| Compte fictif | Groupe | Documents visibles |
|---|---|---|
| alice | tech_pompes | Pompes |
| karim | tech_compresseurs | Compresseurs |
| sara | responsables | Tous |

La documentation de l'API est sur http://localhost:8000/docs.

## Fonctionnement

1. `extract.py` lit chaque page avec PyMuPDF et passe à l'OCR local si le texte est absent ou illisible.
2. `scripts/ingest.py` découpe les pages en passages, calcule les vecteurs BGE-M3 et les range dans Qdrant.
3. `store.py` applique le filtre de groupe **dans** la requête Qdrant.
4. `rag.py` interroge le modèle avec le prompt versionné `prompts/answer_v1.yaml`.
5. `verify.py` compare chaque extrait cité au passage d'origine. Sans citation vérifiable, la réponse n'est pas affichée.

Les numéros de page sont ceux du fichier PDF, parfois décalés par rapport aux numéros imprimés.

## Tests et mesures

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\evaluate.py retrieval
.venv\Scripts\python.exe scripts\evaluate.py answers
```

Résultats : `docs/rapport_tests_etape1.md`.

## Droits sur les documents

Les PDF ne sont pas dans le dépôt, seulement leurs liens (`corpus/liste_documents.csv`). Les documents du DOE
sont librement copiables en citant la source, hors éléments de tiers. Les autres sont protégés et leur
utilisation comme « documents autorisés » reste à confirmer avec l'enseignant.
