# Avancement

| Étape | Contenu | État |
|---|---|---|
| 0. Préparation | Cadrage, architecture, risques, choix du corpus | Fait |
| 1. RAG textuel (V1) | Ingestion, Qdrant, API, interface, accès, tests | En cours |
| 2. Images et fine-tuning (V2) | VLM, recherche d'images, reranker adapté | À faire |
| 3. Agent et MCP (V3) | LangGraph, serveur MCP, tickets approuvés | À faire |
| 4. Bot et déploiement (V4) | Telegram, Docker Compose, sécurité, évaluation | À faire |

## Étape 1 en détail

- [x] L1.1 Note de cadrage et architecture
- [x] L1.2 Pipeline d'ingestion (40 documents, 4 588 passages)
- [x] L1.3 Index Qdrant (4 588 passages, bonne page dans les 5 premiers résultats pour 19 questions sur 20)
- [ ] L1.4 API et chaîne RAG (code écrit, réponses pas encore mesurées)
- [ ] L1.5 Interface Streamlit (connexion testée, questions pas encore)
- [ ] L1.6 Rapport de tests documentaires et d'accès
