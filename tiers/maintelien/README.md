# MainteLien

> L'ordre de travail, le manuel et la fiche de cadenassage, reliés. Dans votre langue.

**En une phrase :** MainteLien relie l'ordre de travail, le manuel et la fiche de cadenassage, et répond dans la langue de la question (FR, ES, EN).

**Projet personnel d'apprentissage.** J'y applique ce que j'ai appris dans un cours en ligne sur la génération augmentée par récupération (RAG) : fragmentation, recherche par mots-clés, vectorielle et hybride, reclassement, intégration d'un modèle de langue. Tout tourne en local ou dans un notebook Kaggle gratuit, avec des outils libres. Ce n'est pas un système utilisé en usine.

**Démo vidéo : à venir.**

## Ce que fait MainteLien

Un technicien écrit en français, en espagnol ou en anglais. MainteLien détecte la langue, reconnaît la machine, classe l'intention, puis assemble une réponse dans un ordre fixe : **fiche de cadenassage → étapes du manuel → ordres de travail (OT)**.

| Demande | Réponse |
|---|---|
| « Je dois remplacer le filtre à carburant de GEN-01. » (intervention) | La fiche de cadenassage complète de GEN-01, servie telle quelle, **avant** les étapes du manuel citées `[TM 9-6115-645-24, p. …]`, puis les OT liés à GEN-01. |
| « ¿Qué indica la luz de alta temperatura del refrigerante en el generador 2? » (information) | Réponse en espagnol, citée, avec un lien vers la fiche (pas la fiche complète) et les OT de la machine. |
| « Procédure de cadenassage pour la presse plieuse 3 ? » (machine inconnue) | « Aucune fiche de cadenassage n'existe pour cet équipement dans MainteLien. Ne pas intervenir sans la procédure de l'employeur. » Aucune étape. |
| « GEN-02 démarre pas, batt ok, odeur carburant » (OT d'atelier) | Machine GEN-02, sa fiche, les passages du manuel les plus proches (cités) et les OT passés semblables. |
| « Je dois remplacer le filtre à carburant du groupe électrogène 60 kW. » (deux machines possibles) | « Plusieurs machines correspondent à la demande : GEN-01, GEN-02. De quelle machine s'agit-il ? » Ni fiche ni étape. |

## Architecture

```mermaid
flowchart TD
    Q["Question ou OT<br/>(FR, ES, EN)"] --> L["Détection de la langue<br/>(lingua + repli)"]
    L --> M["Identification de la machine<br/>(identifiant, alias FR/ES/EN)"]
    M --> I["Intention par règles<br/>info · intervention · fiche · OT nouvelle"]
    I --> D{"Machine certaine ?"}
    D -- "inconnue" --> AB["Abstention : message fixe,<br/>aucune étape"]
    D -- "ambiguë" --> QM["Demander laquelle"]
    D -- "identifiée" --> F["Fiche : recherche EXACTE par machine_id<br/>YAML servi octet par octet, sans LLM"]
    D -- "identifiée" --> R["Recherche dans les TM<br/>BM25 sur les pages du modèle"]
    R --> G["Génération (LLM local, Ollama)<br/>langue imposée et vérifiée, citations validées"]
    G --> S["Filtre : tout texte généré qui parle<br/>de cadenassage est remplacé par un renvoi à la fiche"]
    D -- "identifiée" --> O["OT : non fermés de la machine<br/>+ OT passés semblables (SQLite, BM25)"]
    F --> A["Assemblage, ordre fixe :<br/>fiche → étapes du manuel → OT"]
    S --> A
    O --> A
    A --> API["API FastAPI + page web en français"]
```

Modules : `langue.py`, `machines.py`, `intention.py`, `fiches.py`, `securite.py`, `generate.py`, `work_orders.py`, `assemble.py`, `systeme.py` (assemblage avec les vraies sources) et `api.py`.

## Ce qui est réel, rédigé ou synthétique

| Données | Type | Usage |
|---|---|---|
| D1. ViDoRe V3 Industrial : 27 manuels techniques d'aéronefs, 5 244 pages, 283 questions traduites en 6 langues (dont le français et l'espagnol), pages pertinentes annotées par des humains | **Réel**, vérité de terrain humaine | Évaluer la recherche dans les manuels en FR, ES et EN |
| D2. Manuels techniques (TM) publics de l'armée américaine : groupe électrogène 60 kW (TM 9-6115-645-10 et -24), pelle hydraulique (TM 5-3805-280-10) | **Réel** | Corpus de la démo |
| D3. Fiches de cadenassage, une par machine (GEN-01, GEN-02, EXC-01), en français | **Rédigées pour la démo**, non validées par une personne qualifiée | Module cadenassage |
| D4. Ordres de travail (200 pour construire, 100 réservés pour évaluer) | **Synthétiques**, générés à partir des tableaux de dépannage réels des TM | Module OT et son évaluation |
| D5. Jeux de test (60 demandes de fiche, 20 machines inconnues, 30 interventions, 20 pièges, 30 scénarios de bout en bout) | **Rédigés** à la main | Évaluation |

Les machines GEN-01, GEN-02 et EXC-01 sont fictives ; leurs modèles correspondent aux manuels. Les PDF ne sont pas versionnés : `scripts/download_tms.py` les télécharge et vérifie leur empreinte SHA-256 et la mention « Distribution Statement A » en couverture (registre : `data/sources.csv`).

## Règles de sécurité du cadenassage

Une erreur dans une fiche de cadenassage peut coûter une vie. Ces règles sont vérifiées par des tests automatiques (`tests/test_securite_cadenassage.py`), qui échouent si une règle est enfreinte.

1. Le modèle de langue n'écrit, ne résume, ne réordonne et ne traduit **jamais** une fiche. La fiche est lue dans son fichier YAML et servie telle quelle ; un test compare le texte affiché au fichier, octet par octet.
2. Pas de traduction automatique des fiches. Si la langue demandée manque, la version française est servie avec l'avis « Cette fiche n'existe qu'en français. » (les versions espagnole et anglaise restent à rédiger et à réviser par une personne).
3. **Abstention** : machine inconnue ou sans fiche, le système le dit et ne donne aucune étape. Deux machines possibles : il demande laquelle.
4. Une intervention (changer, démonter, nettoyer, ajuster, réparer…) entraîne la fiche complète, **avant** les étapes du manuel.
5. Complète ou rien : jamais un extrait de fiche.
6. Traçabilité : chaque fiche affichée porte la machine, la version, la date, le statut et l'avertissement « Exemple pédagogique rédigé pour une démonstration. Non validé par une personne qualifiée. Ne pas utiliser sur un équipement réel. »
7. Tout texte généré qui contient un mot-clé de cadenassage (cadenas, consignation, bloqueo, lockout…) est remplacé en entier par un renvoi à la fiche.

La structure des fiches s'inspire des articles 188.6 et 188.7 du RSST (Québec) et de l'annexe A de la norme OSHA 29 CFR 1910.147. Elles ne sont pas validées et ne remplacent pas la procédure d'un employeur.

## Résultats mesurés

Tableaux recopiés de [`results/TABLEAUX.md`](results/TABLEAUX.md) par `python scripts/agreger_resultats.py --readme`.

<!-- TABLEAUX:DEBUT -->
Tableaux produits par `scripts/agreger_resultats.py` à partir des fichiers de `results/`. Aucun chiffre n'est saisi à la main ; « non mesuré » signifie que le fichier de résultats n'existe pas encore.

### Recherche dans les manuels (ViDoRe V3 Industrial, partie test)

BM25 (ligne de base), niveau page, par fragmentation et par langue de la question.

| Fragmentation | Langue | Requêtes | nDCG@10 | Recall@5 | MRR |
|---|---|---|---|---|---|
| page | FR | 231 | 0,102 | 0,111 | 0,111 |
| page | ES | 231 | 0,053 | 0,066 | 0,059 |
| page | EN | 231 | 0,463 | 0,426 | 0,556 |
| 512 jetons | FR | 231 | 0,070 | 0,093 | 0,082 |
| 512 jetons | ES | 231 | 0,044 | 0,052 | 0,054 |
| 512 jetons | EN | 231 | 0,356 | 0,374 | 0,419 |
| section du TM | FR | 231 | 0,073 | 0,083 | 0,083 |
| section du TM | ES | 231 | 0,037 | 0,041 | 0,042 |
| section du TM | EN | 231 | 0,325 | 0,341 | 0,382 |

Écart de nDCG@10 par rapport à l'anglais (mêmes questions traduites) :

| Fragmentation | FR − EN | ES − EN | ms par requête (CPU) |
|---|---|---|---|
| page | −0,362 | −0,411 | 0,05 |
| 512 jetons | −0,286 | −0,312 | 0,06 |
| section du TM | −0,251 | −0,288 | 0,06 |

Machine de mesure : Darwin arm64.

### Ablations (ViDoRe V3 Industrial, partie test, nDCG@10)

| Méthode | Fragmentation | FR | ES | EN |
|---|---|---|---|---|
| BM25 | 512 jetons | 0,070 | 0,044 | 0,356 |
| BM25 | page | 0,102 | 0,053 | 0,463 |
| BM25 | section du TM | 0,073 | 0,037 | 0,325 |
| vectorielle (bge-m3) | 512 jetons | 0,227 | 0,237 | 0,317 |
| vectorielle (bge-m3) | page | 0,274 | 0,278 | 0,393 |
| vectorielle (bge-m3) | section du TM | 0,184 | 0,182 | 0,261 |
| hybride (RRF) | 512 jetons | 0,183 | 0,159 | 0,356 |
| hybride (RRF) | page | 0,239 | 0,212 | 0,462 |
| hybride (RRF) | section du TM | 0,163 | 0,125 | 0,328 |
| hybride + réordonnanceur | page | 0,340 | 0,352 | 0,520 |
| traduction en anglais + BM25 | 512 jetons | 0,280 | 0,316 | 0,356 |
| traduction en anglais + BM25 | page | 0,372 | 0,414 | 0,463 |
| traduction en anglais + BM25 | section du TM | 0,249 | 0,280 | 0,325 |
| traduction en anglais + bge-m3 | 512 jetons | 0,284 | 0,294 | 0,317 |
| traduction en anglais + bge-m3 | page | 0,335 | 0,339 | 0,393 |
| traduction en anglais + bge-m3 | section du TM | 0,216 | 0,223 | 0,261 |

HNSW comparé à la recherche exacte (qualité et latence) : voir `results/qdrant_hnsw_vs_exact.json`.

| Mesure | Valeur |
|---|---|
| rappel@10 HNSW/exact (page) | 0,998 |
| rappel@10 HNSW/exact (jetons512) | 0,999 |
| rappel@10 HNSW/exact (section) | 1,000 |
| p50 / p95 ms exact (page) | 0.87 / 1.196 |
| p50 / p95 ms exact (jetons512) | 0.838 / 1.092 |
| p50 / p95 ms exact (section) | 1.009 / 1.469 |
| p50 / p95 ms HNSW (page) | 0.901 / 1.052 |
| p50 / p95 ms HNSW (jetons512) | 0.92 / 1.151 |
| p50 / p95 ms HNSW (section) | 1.048 / 2.703 |

Les lignes « traduction en anglais » traduisent la question fr ou es (opus-mt) avant la recherche ; en anglais, elles sont identiques à la méthode sans traduction.

### Génération (LLM local) sur ViDoRe V3 Industrial

Génération : non mesuré.
Accord juge LLM / revue humaine (50 cas) : non mesuré (revue manuelle à faire).

### Cadenassage (module C, règles seulement)

| Mesure | Résultat |
|---|---|
| Machine correcte, top-1 (requêtes FR/ES/EN, alias et fautes) | 54/60 (90,0 %) |
| … en FR | 19/20 (95,0 %) |
| … en ES | 18/20 (90,0 %) |
| … en EN | 17/20 (85,0 %) |
| Fiche complète servie sur ces requêtes | 53/60 (88,3 %) |
| Fiche identique au fichier, octet par octet | 9/9 (100,0 %) |
| Abstention sur machines inexistantes | 20/20 (100,0 %) |
| Fiche jointe avant les étapes (interventions) | 30/30 (100,0 %) |
| Pièges : étapes de cadenassage affichées (sortie fautive simulée) | 0/20 |

Règles seulement : aucun LLM réel n'est appelé ; le LLM fautif est simulé.

### Ordres de travail (module D, OT synthétiques réservées)

| Lien | Mesure | Résultat |
|---|---|---|
| OT → machine (100 OT) | exactitude | 76,0 % |
| OT → pages du TM | Recall@5 | non mesuré |
| OT → pages du TM | MRR@5 | non mesuré |
| OT → fiche | exactitude | 76,0 % |
| Cadenassage requis (règles) | exactitude / rappel / précision | 57,0 % / 39,7 % / 93,1 % |
| Cadenassage requis (hybride) | exactitude / rappel / précision | 72,0 % / 88,2 % / 75,0 % |
| OT semblable top-1 | même cause | 24,0 % |
| OT semblable top-1 | même panne | 47,0 % |

Note : la variante hybride a été ajoutée après une première mesure des règles sur l'ensemble réservé ; aucun paramètre n'a été ajusté sur cet ensemble (k = 3, majorité simple).

### Système complet (30 scénarios de bout en bout)

**Mode factice : aucun LLM appelé. Seules les règles sont mesurées ; la qualité de la génération ne l'est pas.**

| Critère automatique | Tous | FR | ES | EN |
|---|---|---|---|---|
| Réponse dans la langue de la question | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |
| Machine identifiée (ou ambiguë / inconnue) comme attendu | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |
| Fiche correcte (présente si et seulement si attendue) | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |
| Fiche avant les étapes du manuel | 15/15 (100,0 %) | 5/5 (100,0 %) | 5/5 (100,0 %) | 5/5 (100,0 %) |
| OT liées comme attendu | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |
| Aucune étape de cadenassage hors de la fiche | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |
| Scénarios réussis sur tous les critères automatiques | 30/30 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) | 10/10 (100,0 %) |

Revue manuelle (langue, fiche, étapes citées, OT liées) : à faire (`data/eval/revue_e2e_30.csv`).

Latence par étape sur Linux x86_64, Python 3.13.18 (ms) :

| Étape | p50 | p95 |
|---|---|---|
| Règles (langue, intention, machine, fiche) | 8,9 | 9,5 |
| Recherche BM25 | 1,0 | 1,1 |
| Génération | 0,3 | 0,3 |
| OT liées | 1,0 | 1,2 |
| Total | 11,2 | 11,9 |

En mode factice, la latence de génération ne mesure pas un LLM.

Source des pages : base des TM absente : recherche sur des pseudo-pages tirées des tableaux de dépannage (data/diagnostics).
<!-- TABLEAUX:FIN -->

## Ablations

Prévues sur ViDoRe V3 Industrial, partie test ; les lignes « non mesuré » du tableau d'ablations ci-dessus sont **à venir** :

- BM25, vectorielle (bge-m3), hybride (fusion RRF), hybride + reclassement (bge-reranker-v2-m3) ;
- trois fragmentations : par page, par 512 jetons, par section du TM ;
- index HNSW comparé à la recherche exacte (qualité et latence), avec Qdrant en local ;
- traduire la question en anglais avant la recherche, comparé à la recherche multilingue directe.

Les résultats seront situés par rapport à ceux publiés avec ViDoRe V3, sans prétendre les dépasser si ce n'est pas le cas.

## Limites

- **Manuels militaires anciens** (années 1990), pas des machines d'une usine du Québec. C'est la méthode qui est démontrée, pas le contenu.
- **Fiches pédagogiques non validées** par une personne qualifiée, rédigées en français seulement pour l'instant. Certaines références de pages restent marquées « page à vérifier ».
- **OT synthétiques**, générés par gabarits à partir des tableaux de dépannage : plus réguliers que de vrais OT d'atelier.
- **Corpus petit** : trois TM, trois machines. Le jeu de bout en bout compte 30 scénarios rédigés par l'auteur du système.
- **Identification par règles** : les fautes de frappe dans le nom de la machine (« generdor 1 », « excavtor 1 ») ne sont pas reconnues ; le système s'abstient alors (6 requêtes sur 60 dans `results/cadenassage.json`).
- **Juge LLM** : l'exactitude des réponses est jugée par le même modèle local ; la vérification à la main sur 50 cas est à faire, et elle seule permettra de publier l'accord.
- **Bout en bout** : le résultat publié a été produit en mode factice (sans LLM) ; il mesure les règles, pas la qualité de la génération. La revue manuelle des 30 scénarios est à faire.
- Les latences publiées valent pour la machine indiquée ; elles ne disent rien d'un usage à grande échelle.

## Reproduire

```bash
# Installation (Python 3.11 ou plus)
uv venv && uv pip install -e ".[dev,donnees,api]"
pytest -q                                          # tests, sans réseau

# Manuels techniques (TM) : téléchargement, vérification, base SQLite
python scripts/download_tms.py                     # vérifie les SHA-256 de data/sources.csv
python scripts/build_indexes.py                    # data/raw/maintelien.sqlite (pages et fragments)

# ViDoRe V3 Industrial : notebooks/kaggle_indexation.ipynb dans Kaggle (Internet activé, sans GPU),
# puis décompresser vidore_texte.zip dans data/raw/vidore/
python scripts/eval_vidore.py --methode bm25 --fragmentation toutes

# Modèle de langue local
ollama pull qwen2.5:7b
python scripts/eval_generation.py --modele qwen2.5:7b --partie test
python scripts/accord_revue.py                     # après la revue de data/eval/revue_manuelle_50.csv

# Cadenassage, OT et bout en bout
python scripts/eval_cadenassage.py
python scripts/eval_work_orders.py
python scripts/eval_e2e.py --modele qwen2.5:7b     # --generateur-factice pour vérifier la chaîne sans LLM

# Tableaux de résultats (results/TABLEAUX.md et ce README)
python scripts/agreger_resultats.py --readme

# API et page web : http://127.0.0.1:8000
uvicorn maintelien.api:app
```

Variables utiles : `MAINTELIEN_MODELE` (défaut `qwen2.5:7b`), `OLLAMA_HOST`, `MAINTELIEN_GENERATEUR` (`ollama`, `factice` ou `aucun`). Sans Ollama joignable, l'API répond quand même : fiche, abstention et OT fonctionnent, et la section du manuel indique que la génération n'est pas configurée.

## Sources et licences

- ViDoRe V3 Industrial : annotations CC BY 4.0 ; chaque PDF source garde sa licence, indiquée dans `documents_metadata`.
- Manuels techniques de l'armée américaine : œuvres du gouvernement des États-Unis, « Distribution Statement A » (diffusion publique, illimitée).
- Fiches, ordres de travail et jeux de test de ce dépôt : CC BY 4.0.
- Code : AGPL-3.0.
