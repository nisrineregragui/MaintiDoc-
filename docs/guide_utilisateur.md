# Guide utilisateur

MaintiDoc répond à des questions sur des pompes et des compresseurs à partir de leurs manuels.
Il ne pilote aucune machine et ne remplace ni les consignes de sécurité ni un technicien habilité.
**Vérifiez toujours la page citée avant d'intervenir** : le modèle peut se tromper.

## Dans le navigateur

1. Démarrer Docker Desktop, puis lancer `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`.
2. Ouvrir http://localhost:8000 et choisir un compte fictif : alice (pompes), karim (compresseurs) ou sara (tout).
3. Choisir une machine en haut, ou glisser la photo de sa plaque dans « Analyse visuelle ».
4. Décrire le problème. Les 6 étapes de la mission s'allument : identification, plaque, manuels, diagnostic, plan, validation.
5. Cliquer sur la page ou le document cité pour ouvrir le manuel à cette page.

Le panneau « État de l'équipement » est une **simulation** : aucun capteur n'est relié.
Une interface plus simple reste disponible sur http://localhost:8501.

## Avec une photo

Photographier de préférence la **plaque signalétique**, nette et de face. Si le modèle est lisible, MaintiDoc cherche
dans le bon manuel. Sinon il demande une précision : une simple ressemblance ne suffit jamais.

Dans « Analyse d'image (OCR) », le bouton **Décrire la photo** fait décrire l'image par un modèle de vision (1 à 2 minutes environ). C'est une aide, pas un diagnostic :
le modèle peut inventer des détails ou en manquer. Il ne choisit jamais l'équipement et ne crée jamais de ticket.

## Tickets

Un ticket est proposé quand la question le demande ou décrit un problème sur un équipement connu.
Relire le brouillon, puis **Approuver** ou **Refuser**. Rien n'est créé avant l'approbation, qui expire après 15 minutes.

## Dans Discord

1. Dans l'interface web, ouvrir Paramètres et cliquer sur « Obtenir un code ».
2. Dans Discord, taper `/start` avec le code affiché (valable 10 minutes, une seule fois).

| Commande | Fonction |
|---|---|
| `/start` | Lier son compte |
| `/ask` | Question sur les manuels |
| `/analyze` | Photo d'un équipement ou de sa plaque |
| `/describe` | Description d'une photo (1 à 2 minutes environ) |
| `/history` | Interventions passées |
| `/tickets` | Tickets ouverts |
| `/create_ticket` | Préparer un ticket |
| `/approve` | Approuver le brouillon affiché |
| `/cancel` | Annuler le brouillon |

Les réponses ne sont visibles que par la personne qui a lancé la commande.
