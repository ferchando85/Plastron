# Laboratoire MLOps (étape 8)

Tout est **local, en laboratoire** : aucun service hébergé, aucun déploiement réel. Ce qui change vraiment dans
Plastron, et que l'on suit ici, c'est la configuration de l'identification (encodeur, seuils, lecture QR).

## Porte de qualité

`serveur/plastron/mlops/porte.py`, sur des résultats enregistrés. Une version candidate passe seulement si :

- la lecture correcte E2 ne baisse pas de plus d'un point par rapport à la version active ;
- l'abstention sur les équipements inconnus reste à 100 % et aucune mauvaise machine n'est rendue ;
- tous les tests de sécurité E3 passent.

`scripts/porte_qualite.py` l'applique en ligne de commande ; l'intégration continue l'exécute à chaque poussée.

## Registre de modèles (MLflow)

`scripts/mlops.py` (MLflow, base SQLite et artefacts hors du dépôt). Une version du modèle enregistré
`plastron-identification` contient sa configuration et ses résultats E2 ; l'alias `production` désigne la version
en service, et l'historique des promotions est gardé dans une étiquette.

Essai complet (`python scripts/mlops.py demo` → `resultats/mlops/registre_demo.json`) :

1. Version 1 : configuration actuelle (lecture QR sur l'image entière). Lecture correcte 83,7 % sur l'E2
   synthétique (`e2_synthetique_qr_reference.json`). Acceptée, devient la version active.
2. Version 2 : candidate qui réduit l'image à 320 pixels de large avant la lecture QR (pour gagner du temps de
   calcul). Mesurée : 54,3 % (`e2_synthetique_qr320.json`), soit une baisse de 29,3 points. **Refusée** par la
   porte ; la version 1 reste active.
3. Déploiement fautif volontaire : la version 2 est rendue active de force, à la main.
4. Retour arrière en une commande, `python scripts/mlops.py retour-arriere` : l'alias revient à la
   version 1 (réussi, 0,01 s).

`python scripts/mlops.py evaluations` enregistre aussi chaque fichier de `resultats/` comme une exécution MLflow
(paramètres et métriques), pour comparer les évaluations dans l'interface de MLflow.

## Suivi de dérive (Prefect)

Le journal de session note désormais chaque identification (statut, voie, score). Le flux Prefect
`scripts/flux_derive.py` compare la répartition des statuts (certain, ambigu, inconnu) d'une période courante à
une période de référence avec l'indice de stabilité de population (PSI) et alerte au-delà de 0,2.

Les sessions sont **synthétiques** (`scripts/sessions_synthetiques.py`) : la vraie session et la vraie voie QR
traitent des images générées ; 200 sessions par période.

| Période courante | « Je ne reconnais pas » | PSI | Alerte |
|---|---|---|---|
| Normale (étiquette de 15 à 36 % du champ) | 2,0 % → 1,5 % | 0,0015 | non |
| Dérive simulée : technicien éloigné (6 à 15 %) | 2,0 % → 50,0 % | 1,868 | oui |

Fichiers : `resultats/mlops/derive_normale.json` et `derive_eloignee.json`.

## Limites

- Les versions comparées ne diffèrent que par la lecture QR : la voie visuelle n'est pas encore mesurée (photos
  D3 manquantes), donc elle n'entre pas encore dans la porte.
- La dérive est démontrée sur des sessions synthétiques ; aucune session réelle de technicien n'a été suivie.
