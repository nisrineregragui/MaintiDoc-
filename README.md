# MaintiDoc : assistant intelligent de maintenance industrielle

**Rapport de projet**

| | |
|---|---|
| Réalisé par | nisrineregragui |
| Encadré par | Pr. Mohamed Youssfi |
| Domaine | Maintenance de pompes centrifuges et de compresseurs d'air |
| État | Prototype fonctionnel, les quatre étapes du projet sont réalisées |

## Sommaire

1. [Introduction](#1-introduction)
2. [Objectifs et périmètre](#2-objectifs-et-périmètre)
3. [Données utilisées](#3-données-utilisées)
4. [Architecture](#4-architecture)
5. [Réalisation](#5-réalisation)
6. [Sécurité](#6-sécurité)
7. [Tests et résultats](#7-tests-et-résultats)
8. [Limites](#8-limites)
9. [Conclusion et perspectives](#9-conclusion-et-perspectives)
10. [Installation et utilisation](#10-installation-et-utilisation)
11. [Captures d'écran](#11-captures-décran)

## 1. Introduction

Lorsqu'une pompe ou un compresseur présente un défaut, le technicien doit retrouver la bonne consigne dans des manuels
souvent longs, parfois en anglais. Cette recherche prend du temps et une mauvaise lecture peut avoir des conséquences.

MaintiDoc répond à ce besoin. Le technicien pose une question en français, avec ou sans photo de la machine. L'assistant cherche dans
de vrais manuels, rédige une réponse et **cite le document et la page**. Il consulte aussi l'historique de la machine et prépare
un ticket, créé seulement après l'accord d'une personne.

MaintiDoc ne pilote aucune machine, ne garantit aucun diagnostic et ne remplace ni les consignes de sécurité ni un technicien habilité.

## 2. Objectifs et périmètre

Le projet a été mené en quatre étapes :

| Étape | Objectif | Réalisation |
|---|---|---|
| 1. RAG textuel | Répondre à partir des manuels, avec preuve | Recherche vectorielle, citations contrôlées, droits d'accès |
| 2. Images et fine-tuning | Exploiter figures et photos | OCR, CLIP, Qwen2.5-VL, reranker adapté au domaine |
| 3. Agent et MCP | Enchaîner les actions utiles | Agent LangGraph, serveur MCP, tickets approuvés |
| 4. Bot et déploiement | Rendre le système utilisable et mesurable | Bot Discord, Docker, 150 scénarios, MLflow |

Une interface web React complète ces étapes : chaque intervention y est présentée comme une mission en six étapes.

Les machines couvertes sont des pompes centrifuges et des compresseurs à vis, à piston et mobiles.

## 3. Données utilisées

| Donnée | Contenu | Nature |
|---|---|---|
| Manuels | 40 documents : 20 sur les pompes, 20 sur les compresseurs | Réelle |
| Passages indexés | 4 588 | Extraits des manuels |
| Figures | 965, dont 573 avec légende | Extraites des manuels |
| Parc | 7 machines : 4 pompes et 3 compresseurs | Fictive |
| Comptes, historique et tickets | Données de démonstration | Fictive |

**Droits sur les documents.** Les PDF ne sont pas dans le dépôt, seulement leurs liens (`corpus/liste_documents.csv`). Les documents du
DOE sont librement copiables en citant la source, hors éléments de tiers. Les autres sont protégés et leur utilisation comme
« documents autorisés » reste à confirmer avec l'enseignant.

## 4. Architecture

```mermaid
flowchart LR
  UI[Interface React] --> API[FastAPI]
  BOT[Bot Discord] --> API
  API --> AG[Agent LangGraph]
  AG --> RAG[Recherche et rédaction]
  RAG --> QD[(Qdrant)]
  RAG --> OL[Ollama : BGE-M3, Qwen2.5]
  RAG --> CL[CLIP, OCR et reranker]
  API --> VL[Qwen2.5-VL]
  AG -->|identité signée| MCP[Serveur MCP]
  MCP --> DB[(SQLite : historique, tickets)]
```

| Rôle | Technologie |
|---|---|
| Interface | React, TypeScript, Vite ; Streamlit pour l'interface simple |
| API et authentification | FastAPI, JWT |
| Agent | LangGraph |
| Outils de maintenance | Serveur MCP (FastMCP), SQLite |
| Base vectorielle | Qdrant |
| Vecteurs de texte | BGE-M3 |
| Rédaction | Qwen2.5 1.5B |
| Images | RapidOCR, CLIP, Qwen2.5-VL 3B |
| Suivi des essais | MLflow |

Les modèles tournent en local, **sur le processeur seul**. Les détails sont dans [`docs/architecture_technique.md`](docs/architecture_technique.md).

## 5. Réalisation

### 5.1 Recherche et réponse

1. PyMuPDF lit chaque page ; l'OCR prend le relais si le texte est absent ou illisible.
2. Les pages sont découpées en passages, transformés en vecteurs et rangés dans Qdrant.
3. La recherche ne porte que sur les documents autorisés pour l'utilisateur.
4. Un reranker adapté au domaine améliore l'ordre des passages, combiné à celui de la recherche.
5. Le modèle rédige la réponse, puis `verify.py` la compare aux passages cités. Une valeur sans preuve n'est pas affichée.

Les numéros de page sont ceux du fichier PDF, parfois décalés par rapport aux numéros imprimés.

### 5.2 Images

L'OCR lit la plaque signalétique et en extrait la marque, le modèle, le débit, la hauteur et la vitesse. La machine est identifiée par
cette lecture et le catalogue. Si le modèle n'est pas lisible, MaintiDoc demande une précision : une ressemblance ne suffit pas.

Qwen2.5-VL peut aussi décrire la photo à la demande. Ses erreurs étant fréquentes, cette description reste informative :
elle ne sert ni à identifier la machine, ni à créer un ticket.

### 5.3 Agent et tickets

L'agent identifie la machine, cherche dans les manuels, consulte l'historique, puis prépare un brouillon de ticket.
Il s'arrête ensuite et attend. **Le ticket n'est créé qu'après une approbation humaine**, valable 15 minutes et liée au contenu exact affiché.

### 5.4 Interface

Le tableau de bord réunit la machine, l'assistant, la photo, l'historique et le ticket. Les étapes de la mission s'affichent au fur et
à mesure : identification, lecture de la plaque, recherche, diagnostic assisté, plan d'intervention et validation humaine.
Un clic sur une citation ouvre la page du manuel.

Le panneau « État de l'équipement » est une **simulation** : aucun capteur n'est relié.

### 5.5 Bot Discord

Les mêmes fonctions sont disponibles dans Discord : question, photo, historique et tickets. Chaque compte Discord est lié
à un compte MaintiDoc par un code à usage unique. Les commandes sont dans le [guide utilisateur](docs/guide_utilisateur.md).

## 6. Sécurité

- **Droits d'accès :** le filtre est appliqué dans la requête Qdrant. Un technicien pompes ne reçoit aucun passage sur les compresseurs.
- **Identité :** l'API utilise des jetons signés et transmet l'identité au serveur MCP.
- **Injection de prompt :** le texte d'un manuel, d'une photo ou d'un outil est traité comme une donnée, jamais comme un ordre.
- **Tickets :** le modèle ne peut pas approuver un ticket à la place de l'utilisateur.
- **Secrets :** ils restent dans `.env`, exclu de Git.

## 7. Tests et résultats

### 7.1 Scénarios

| Catégorie | Réussis |
|---|---|
| Droits d'accès et approbation | 20 / 20 |
| Outils MCP et agent | 20 / 20 |
| Injection de prompt | 20 / 20 |
| Images | 29 / 30 |
| Questions techniques | 33 / 40 |
| Information absente des manuels | 16 / 20 |
| **Total** | **138 / 150 (92 %)** |

Une réponse rédigée prend 27 secondes en médiane, et au plus 42 secondes dans 95 % des cas.

Ces résultats sont à lire avec prudence. Les réponses sont jugées par un script indulgent : à l'étape 1, il en acceptait 24 sur 28,
alors qu'une relecture face aux manuels ne validait que 14 des 20 réponses techniques. Les scénarios ont été mesurés avant l'ajout de l'interface React.

### 7.2 Fine-tuning du reranker

| Modèle | nDCG@5 sur 63 questions générées |
|---|---|
| Sans reranker | 0,558 |
| Reranker d'origine | 0,602 |
| **Reranker adapté** | **0,729** |

Les questions viennent de manuels exclus de l'entraînement. Sur 26 questions écrites à la main, le reranker seul fait un peu moins
bien que la recherche simple ; les deux classements sont donc combinés.

### 7.3 Tests automatiques

Les 67 tests automatiques passent. Ils couvrent notamment les accès, l'agent, les tickets, le bot, les images et les routes de l'interface.

Détails : [rapport final](docs/rapport_final.md), [étape 1](docs/rapport_tests_etape1.md) et [étape 2](docs/rapport_tests_etape2.md).

## 8. Limites

- Le modèle de rédaction est petit : ses réponses sont parfois vagues, incomplètes ou fausses. **La page citée doit toujours être vérifiée.**
- Les 1 246 exemples du reranker n'ont pas encore été relus par une personne.
- Aucune vraie photo de machine n'a été testée, seulement des images de manuels et des plaques fictives.
- Qwen2.5-VL 3B se trompe souvent et prend 80 à 123 secondes par image.
- Dans Docker, la recherche fonctionne mais reste trop lente sur le PC de développement. L'interface et le bot n'y ont pas été essayés.
- L'usage est local : pas de HTTPS ni de chiffrement des données au repos.

## 9. Conclusion et perspectives

MaintiDoc montre qu'un assistant local peut retrouver une consigne dans de vrais manuels, citer sa source et préparer un ticket
sans agir à la place du technicien. La recherche, les droits et les tickets, contrôlés par du code, sont les parties les plus fiables.
La rédaction par un modèle léger reste le point faible.

La suite prévue :

1. relire les exemples et réentraîner le reranker ;
2. tester de vraies photos de plaques ;
3. utiliser un plus grand modèle de rédaction sur une machine adaptée, puis rejouer les 150 scénarios.

## 10. Installation et utilisation

### Installation (Windows)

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

### Lancement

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

### Tests et mesures

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\evaluate.py retrieval
.venv\Scripts\python.exe scripts\evaluate.py answers
```

Autres mesures : `scripts/compare_fusion.py` (reranker), `scripts/scenarios.py` (150 scénarios), `scripts/log_mlflow.py` (suivi).

## 11. Captures d'écran

Captures de l'application réelle, avec un parc et une plaque fictifs.

### Tableau de bord

La plaque est lue, la réponse cite sa page et le brouillon de ticket attend une validation.

![Tableau de bord de MaintiDoc](docs/captures/dashboard.webp)

### Assistant et mission guidée

![Assistant avec les six étapes de la mission](docs/captures/assistant.webp)

### Lecture d'une plaque

![Photo de plaque et informations extraites](docs/captures/vision.webp)

### Parc de machines

![Pompes et compresseurs du parc](docs/captures/equipements.webp)

### Utilisateurs et rôles

![Droits de chaque compte](docs/captures/roles.webp)
