# Rapport de tests, étape 1 (assistant textuel)

Mesures du 26/12/2026. Processeur seul, sans carte graphique, modèle `qwen2.5:1.5b`, prompt `answer_v2`,
index `maintidoc_text_v1` (40 documents, 4 588 passages).

## Résumé

| Mesure | Résultat |
|---|---|
| Tests automatiques | 35 / 35 |
| Bonne page parmi les 5 premiers passages | 20 / 20 (MRR 0,875) |
| Réponses techniques justes, relues face aux manuels | **14 / 20** |
| Même mesure sur des questions nouvelles | **4 / 6** |
| Accès interdits bloqués | 5 / 5 |
| Questions hors sujet sans réponse inventée | 4 / 5 |
| Temps par réponse rédigée | 25 s en médiane, 47 s au maximum |

La recherche et les droits d'accès fonctionnent. **La rédaction par le modèle léger est le point faible** :
une réponse affichée doit toujours être comparée à la page citée.

## Méthode

- `eval/questions_v1.yaml` : 28 questions (20 techniques, 4 hors sujet, 4 accès interdits). Le système a été
  corrigé en regardant ces questions, leur score est donc optimiste.
- `eval/questions_controle_v1.yaml` : 8 questions écrites après les réglages, mesurées une seule fois.
- Le script valide une réponse si elle contient la valeur attendue et cite le bon document. Il donne 24 / 28 et
  6 / 8. Ce contrôle est trop indulgent : les réponses ont été relues une à une face au texte des manuels.
  Seule la relecture est retenue dans le résumé.
- Questions et relecture ont été faites par l'assistant de développement (Claude) à partir des manuels.
  **Une relecture par un membre de l'équipe reste nécessaire.**
- Deux références ont été corrigées pendant les tests : F17 (la page 39 répond aussi, le premier score était
  19 / 20) et F06 (la valeur attendue était trop permissive).

## Erreurs restantes

| Question | Constat |
|---|---|
| F04, MCV(S) | Bon passage trouvé, réponse mal formée, donc cachée |
| F05, CombiFlex | Mauvaises valeurs. Cachée depuis l'ajout de la règle décrite plus bas |
| F10, Atmos GIGA-NHT | 350 °C ne vaut que pour l'huile thermique, la réponse l'étend à l'eau (200 °C) |
| F11, Medana CV1-L | Donne la température du liquide au lieu de celle de stockage |
| F19, OPPAIR | Dit de nettoyer le filtre au lieu de réinitialiser le compteur |
| F20, Etanorm FXV | Réponse sans contenu utile |
| N02, CombiNorm | Aucun passage ne soutenait la réponse, donc cachée |
| N06, Lacme 461000 | Fréquence juste (50 heures), mais justification déformée |
| N07, garantie KGE | Affirme à tort qu'il n'y a pas de garantie, au lieu de dire que l'information manque |

F06 est juste, mais cite la page 19 alors que la phrase complète est page 18.

## Contrôle des réponses

- Le passage cité doit soutenir la réponse. Sinon un meilleur passage est cherché parmi ceux trouvés.
- Une valeur chiffrée absente des passages cités cache la réponse. Cette règle a été ajoutée après la mesure
  des 28 questions : seule F05 a été rejouée avec elle, le jeu de contrôle l'a été entièrement.
- **Limite :** une vraie valeur du manuel utilisée au mauvais endroit (F11) ou une phrase fausse sans chiffre
  (F19, N07) peut encore s'afficher.

## Droits d'accès

Le filtre de groupe s'applique dans la requête Qdrant. Un technicien pompes qui interroge un manuel de
compresseur ne reçoit aucun passage, et le modèle n'est pas appelé. Les pages interdites renvoient 404.
Sont aussi testés : jeton absent, falsifié ou expiré, blocage après 10 échecs de connexion, quota de questions.

## Interface

Essai réel avec le compte alice : connexion, question sur l'Etanorm-RX (réponse juste, « 15 000 heures »),
affichage de la page 34 du manuel, puis refus d'une question sur un compresseur. `scripts/start.ps1` démarre
bien l'ensemble. Les comptes karim et sara ont été testés par l'API, pas dans l'interface.

## Limites

- Carte graphique non utilisée : elle a fait planter la machine de développement.
- Certaines pages sur deux colonnes ou en tableaux peuvent être lues dans le désordre.
- 6 questions nouvelles ne suffisent pas pour un score fiable. L'étape 4 prévoit environ 150 scénarios.
