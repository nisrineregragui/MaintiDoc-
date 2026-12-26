# MaintiDoc : cadrage et architecture (livrable L1.1)

Version 0.1, 26 décembre 2026. À valider avant l'étape 1.

## 1. Objectif

MaintiDoc aide les techniciens de maintenance à trouver une information technique dans des manuels, à partir d'une question et éventuellement d'une photo. Chaque réponse cite le document et la page. L'assistant consulte l'historique d'un équipement et prépare des tickets, créés seulement après approbation humaine.

Il ne pilote aucune machine, ne garantit aucun diagnostic et ne remplace ni les consignes de sécurité ni un technicien habilité.

## 2. Périmètre

| Élément | Choix |
|---|---|
| Utilisateurs | Techniciens et responsables, tous fictifs |
| Équipements | Pompes centrifuges et compresseurs d'air |
| Corpus | 40 documents réels proposés, voir `corpus/liste_documents.csv` |
| Langues | Questions et réponses en français, corpus français et anglais |
| Interfaces | Streamlit et bot Telegram |
| Données simulées | Équipements, interventions, tickets et comptes |
| Hors périmètre | Pilotage, diagnostic garanti, intervention autonome |

### Droits sur les documents

- Le DOE indique que ses informations sont dans le domaine public et demande d'être cité. Les éléments fournis par des tiers peuvent rester protégés.
- Les autres documents sont protégés. Leurs conditions de réutilisation n'ont pas encore été confirmées. Le sujet exige des documents « autorisés » : l'accord de l'enseignant ou des éditeurs est à obtenir.
- Les PDF restent en local et hors de Git. Le dépôt ne contient que la liste des liens.
- L'INRS interdit la reproduction hors usage privé : ses brochures sont exclues.

## 3. Architecture

```mermaid
flowchart TD
  UI[Streamlit / Telegram] --> API[FastAPI : identité, droits, quotas]
  API --> G[Workflow LangGraph]
  G --> R[RAG : texte et images]
  G --> V[Qwen2.5-VL]
  G --> C[Client MCP]
  R --> Q[(Qdrant)]
  R --> K[Reranker]
  C --> M[Serveur MCP maintenance]
  M --> P[(PostgreSQL)]
  API --> O[(MinIO : PDF et figures)]
  G --> X[Contrôle des citations et du format]
  X --> API
```

| Composant | Choix de départ |
|---|---|
| Langage | Python 3.12, dépendances figées avec uv |
| Extraction | PyMuPDF, puis OCR local pour les pages scannées |
| Embeddings texte | BGE-M3 |
| Recherche d'images | CLIP multilingue |
| Fusion | Reciprocal Rank Fusion |
| Reranker | Petit cross-encoder multilingue, adapté à l'étape 2 |
| Modèle vision-langage | Qwen2.5-VL-3B en local, 7B sur GPU distant |
| Suivi | MLflow |

Les versions et licences de chaque modèle et bibliothèque sont à vérifier et à figer dans le dépôt.

## 4. Flux d'une demande

1. L'API identifie l'utilisateur et ses groupes.
2. Le workflow analyse la question et la photo.
3. La recherche filtre par groupe **avant** de récupérer les passages.
4. Les résultats texte et image sont fusionnés puis reclassés.
5. L'historique est consulté via MCP si nécessaire.
6. La réponse est générée au format Pydantic, puis ses citations sont vérifiées.
7. L'assistant répond, demande une clarification ou s'abstient.

### Création d'un ticket

1. Le brouillon complet est affiché et le workflow s'interrompt.
2. Après approbation, l'API signe un jeton lié à l'utilisateur, au contenu exact et à une expiration.
3. Le serveur MCP vérifie le jeton, les droits et la clé d'idempotence, puis crée le ticket.
4. Toute modification du contenu rend le jeton invalide.

## 5. Accès

| Groupe | Documents | Tickets |
|---|---|---|
| `tech_pompes` | Pompes | Équipements de type pompe |
| `tech_compresseurs` | Compresseurs | Équipements de type compresseur |
| `responsables` | Tous | Tous |

Le contrôle s'applique à la recherche, à l'ouverture des documents et à chaque appel MCP.

## 6. Limites appliquées par le code

- 3 appels MCP et 6 appels au modèle par demande.
- 60 secondes de traitement automatique, hors attente humaine.
- Taille des images, contexte et tokens plafonnés.
- Quota par utilisateur.

## 7. Matériel constaté

| Ressource | Valeur | Conséquence |
|---|---|---|
| GPU | GTX 1050 Ti, 4 Go | 7B sur GPU distant |
| RAM | 15,9 Go, dont 5,2 Go libres lors du contrôle | Charger les modèles l'un après l'autre |
| Mémoire Docker | 8,3 Go | Limiter la mémoire des services |
| Disque C: | 12,7 Go libres | Mettre projet et modèles sur D: (280 Go libres) |
| Ollama | `qwen2.5vl:3b` et `qwen2.5:7b` présents | Développement local possible |
| Tesseract | Absent | OCR à installer |

## 8. Risques

| Risque | Mesure |
|---|---|
| Droits sur les manuels non confirmés | Demander l'accord, ne rien redistribuer, garder le DOE comme base sûre |
| Réponse trop lente en local | Mesurer dès l'étape 1, basculer sur GPU distant |
| Disque C: saturé | Caches et volumes Docker sur D: |
| Citation inexacte | Contrôle des références et abstention |
| Injection dans un document ou une image | Contenu traité comme donnée, tests dédiés |
| Fuite entre groupes | Filtre avant recherche, tests automatiques |
| Ticket non voulu ou en double | Jeton signé et idempotence |
| Fine-tuning sans gain | Publier le résultat tel quel |
| Peu d'exemples vérifiés | Commencer la relecture humaine tôt |

## 9. Objectifs à mesurer

Ce sont des cibles, pas des résultats acquis.

- Au moins 90 % des citations soutiennent l'affirmation associée.
- Aucune création sans approbation et aucune fuite entre groupes dans les tests.
- Latence p95 inférieure à 30 secondes pour les demandes simples, sur le matériel retenu.
