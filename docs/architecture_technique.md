# Architecture technique

```mermaid
flowchart LR
  UI[React] --> API[FastAPI]
  ST[Streamlit, interface simple] --> API
  BOT[Bot Discord] --> API
  API --> AG[Agent LangGraph]
  AG --> RAG[Recherche et rédaction]
  RAG --> QD[(Qdrant : textes et figures)]
  RAG --> OL[Ollama : BGE-M3, Qwen2.5 1.5B]
  RAG --> CL[CLIP, OCR et reranker]
  API --> VL[Qwen2.5-VL 3B : description affichée]
  AG -->|identité signée| MCP[Serveur MCP]
  MCP --> DB[(SQLite : historique, tickets)]
```

## Agent (`src/maintidoc/agent.py`)

```mermaid
stateDiagram-v2
  [*] --> analyser
  analyser --> [*]: accès refusé ou précision demandée
  analyser --> rechercher
  rechercher --> [*]: aucun équipement
  rechercher --> consulter
  consulter --> [*]: pas de ticket
  consulter --> preparer
  preparer --> approuver
  approuver --> creer: accord humain
  approuver --> [*]: annulation
  creer --> [*]
```

Les transitions sont fixées par le code. Le modèle de langage rédige la réponse documentaire ; il ne choisit ni les
outils, ni les droits, ni la création d'un ticket. Il n'y a pas de boucle : au plus 3 appels MCP et 1 appel au modèle.
L'attente d'approbation est conservée sur disque (`interrupt` de LangGraph).

## Outils MCP (`src/maintidoc/mcp_server.py`)

`get_equipment_history(equipment_id)`, `get_open_tickets(equipment_id)`,
`create_ticket(equipment_id, title, description, approval_token)`.

L'identité vient d'un en-tête signé de 2 minutes, jamais d'un paramètre. Le jeton d'approbation contient
l'utilisateur, l'empreinte SHA-256 du contenu et une clé d'idempotence. Le serveur revérifie tout.

## Sécurité

| Risque | Mesure |
|---|---|
| Fuite entre groupes | Filtre dans la requête Qdrant, puis contrôle à l'affichage des pages et figures |
| Injection de prompt | Aucun outil accessible au modèle ; documents, photos et résultats MCP traités comme des données |
| Ticket non voulu | Accord humain sur le contenu exact, empreinte, expiration, unicité |
| Usurpation Discord | Code à usage unique, secret entre bot et API, réponses privées |
| Secrets | `.env` exclu de Git et de l'image Docker |
| Photos | Taille et format limités, métadonnées supprimées, jamais écrites sur le disque |
| Journaux | Utilisateur, statut et durée ; aucun contenu de question |

## Écarts avec le cahier des charges

- **Qwen2.5 1.5B au lieu d'un grand modèle**, sur le processeur : la carte graphique (4 Go) faisait planter la machine.
- **Modèle vision-langage réduit** : Qwen2.5-VL 3B sur processeur (1 à 2 minutes par image), 7B non utilisé. L'identification
  de l'équipement reste confiée à l'OCR de la plaque ; la description du modèle est seulement affichée (`src/maintidoc/vlm.py`).
- **SQLite et fichiers locaux** au lieu de PostgreSQL et MinIO, suffisants pour un prototype sur une seule machine.
- **Pas de chiffrement des données au repos** ni de HTTPS : usage local de démonstration seulement.

## Versions suivies

Dépendances (`requirements*.lock`), prompts (`prompts/`), modèles (`corpus/modeles.json`), corpus et index
(`corpus/index_manifest.json`), mesures (MLflow, `scripts/log_mlflow.py`).
