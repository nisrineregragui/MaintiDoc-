# Rapport de tests, étape 2 : figures, photos et reranker

Mesures du 26 décembre 2026, sur processeur. Les jeux de questions ont été écrits ou générés pendant le projet
et **n'ont pas encore été relus par l'équipe** : les chiffres sont provisoires.

## Figures

965 figures extraites, dont 573 avec légende. Recherche sur 12 questions :

| Méthode | Rappel@1 | Rappel@5 | MRR |
|---|---|---|---|
| Légendes seules (retenue) | 0,667 | 0,917 | 0,804 |
| CLIP seul | 0,083 | 0,25 | non conservé |
| Fusion légendes et CLIP | 0,417 | 1,0 | 0,639 |
| Fusion et reranker d'origine | 0,667 | 0,917 | 0,781 |

La fusion retrouve toutes les figures dans les cinq premières, mais place moins souvent la bonne en tête.
Avec 12 questions, une seule question change un rappel de 0,083 : les petits écarts ne prouvent rien.

## Photos

- 40 images de manuels déformées pour imiter des photos : bon manuel en premier 27 fois, figure exacte dans les cinq premières 21 fois.
- Plaque fictive envoyée à l'API : bonne réponse et bonne page avec alice, rien de révélé à karim.
- Photo sans plaque lisible : demande de précision.
- **Aucune photo réelle d'équipement n'a été testée.**

## Reranker

250 questions générées automatiquement, 1 246 exemples, séparés par manuel entre entraînement, validation et test.
Le bon passage figure parmi les 20 candidats pour 92 des 99 questions de validation et de test.

Résultats sur les 63 questions de test :

| Version | nDCG@5 | MRR@10 | Bon passage en premier |
|---|---|---|---|
| Sans reranker | 0,558 | 0,538 | 0,429 |
| Reranker d'origine | 0,602 | 0,575 | 0,444 |
| Reranker entraîné (2 passages, 751 exemples) | **0,729** | **0,701** | **0,619** |

Les manuels de test n'ont servi ni à l'entraînement ni au choix du modèle. Le modèle n'a donc pas appris ces documents par cœur.

### Pourquoi le reranker ne décide pas seul

Les questions générées ressemblent aux exemples d'entraînement, ce qui avantage le reranker entraîné.
Nous avons donc aussi mesuré 26 questions écrites à la main (`scripts/compare_fusion.py`) :

| Jeu | Méthode | Premier | Rappel@4 | MRR@10 |
|---|---|---|---|---|
| Validation (36) | Recherche seule | 0,583 | 0,778 | 0,666 |
| | Reranker entraîné | 0,667 | 0,917 | 0,782 |
| | Fusion des deux | 0,694 | 0,917 | 0,781 |
| Test (63) | Recherche seule | 0,429 | 0,635 | 0,538 |
| | Reranker entraîné | 0,619 | 0,810 | 0,701 |
| | Fusion des deux | 0,460 | 0,746 | 0,597 |
| Écrites à la main (26) | Recherche seule | 0,769 | 0,962 | 0,852 |
| | Reranker entraîné | 0,692 | 0,962 | 0,824 |
| | Fusion des deux | 0,769 | 1,000 | 0,875 |

**Choix retenu : la fusion.** Elle fait mieux que la recherche seule en MRR sur les trois jeux, alors que le reranker seul
recule sur les questions écrites à la main. Elle est en revanche nettement moins bonne que le reranker seul sur le test généré.
Les questions écrites à la main ont pesé dans ce choix : leur score n'est donc plus une mesure indépendante.
Sur les 20 questions de l'étape 1, le MRR passe de 0,875 à 0,863 et le rappel@5 reste à 1 : aucun gain visible sur ce jeu.

Coût : environ 2 secondes de plus par question sur le processeur.

### Limites

- Aucun des exemples n'a été vérifié par un humain, alors que la feuille de route en demande des vérifiés.
  Il faudra réentraîner après la relecture (`ui/relecture.py`).
- 26 questions, c'est peu : une seule question change un score de 0,038.
