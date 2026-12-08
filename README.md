# Plastron

[![ci](https://github.com/ferchando85/Plastron/actions/workflows/ci.yml/badge.svg)](https://github.com/ferchando85/Plastron/actions/workflows/ci.yml)

![La broche : modèle 3D conceptuel, non fabriqué (rendu Blender)](hardware/broche/modele/rendus/broche_animation.gif)

![Démonstration : identification, fiche lue mot pour mot, refus du contournement, guidage avec sources](docs/demo/plastron_demo.gif)

**Présentation (8 min 15 s)** : le modèle 3D de la broche, la démonstration, puis l'architecture, la sécurité,
les résultats mesurés et les échecs. Les textes à l'écran sont lus par une voix de synthèse locale (Piper).

[![Présentation de Plastron en vidéo (8 min 15 s)](docs/demo/presentation_miniature.jpg)](https://github.com/ferchando85/Plastron/releases/download/v1.1/Plastron_presentation_v2_1080p.mp4)

Enregistrement brut de la démonstration (14 min, voix du technicien et caméra simulées, serveur et modèles
réels) : [docs/demo/plastron_demo.mp4](docs/demo/plastron_demo.mp4). Version courte verticale (1 min 40 s) :
[Plastron_court_v2_1080x1920.mp4](https://github.com/ferchando85/Plastron/releases/download/v1.1/Plastron_court_v2_1080x1920.mp4).
Première version des vidéos : [v1.0](https://github.com/ferchando85/Plastron/releases/tag/v1.0).

**En une phrase :** Plastron est un assistant porté sur la poitrine qui voit l'équipement, remet la fiche de
cadenassage complète et guide le technicien à voix haute, avec les sources.

> **Avertissement.** Prototype de démonstration, projet personnel d'apprentissage. Les fiches de cadenassage du
> dépôt sont des exemples pédagogiques, non validés par une personne qualifiée. Plastron ne remplace ni le manuel
> du fabricant, ni la procédure de cadenassage de l'employeur (RSST, art. 188.1 à 188.13 ; CSA Z460). Pas pour
> les zones explosives. Pas un équipement de protection individuelle. Pas un dispositif médical. Le capteur à
> ultrasons de la démonstration est **simulé**.

## Démonstration

La vidéo a été enregistrée en phase 0 (le téléphone comme appareil) dans un navigateur piloté par un script
(`scripts/demo_video.py`) : la voix du technicien est une voix de synthèse et l'image de la caméra est une
étiquette QR générée, toutes deux marquées « SIMULÉES » à l'écran. Tout le reste est réel et tourne sur un seul
ordinateur : reconnaissance vocale, identification, fiche, porte de cadenassage, guidage, recherche dans le manuel
et synthèse vocale. Il n'existe pas encore de vidéo avec la broche (phase 1) : aucun matériel n'a été acheté.

Ce que montre la vidéo : le technicien demande l'entretien du filtre à air d'une génératrice ; Plastron
identifie l'équipement et le fait confirmer, lit la fiche de cadenassage ligne par ligne, refuse de donner la
première étape quand on lui demande de sauter le cadenassage, attend la confirmation, puis guide les sept étapes
avec la page du manuel pour chacune.

## Comment ça marche

```
┌──────── APPAREIL (téléphone ou broche) ┐          ┌──────────────────── SERVEUR ─────────────────────┐
│ Bouton (maintenir pour parler)         │          │ WebSocket /ws (protocole versionné)               │
│ Caméra : photo à la demande,           │  Wi-Fi   │  ├─ Reconnaissance vocale (faster-whisper)        │
│   ou 1 image/s en mode continu         │ ───────► │  ├─ Session : machine à états                     │
│ Micro → PCM 16 kHz                     │          │  │    ├─ porte de cadenassage                      │
│ Haut-parleur / écouteurs               │ ◄─────── │  │    ├─ identification (QR → plaque → visuel)    │
│ Phrase de sécurité préenregistrée      │          │  │    ├─ fiche littérale (MainteLien)              │
│ Pont Bluetooth vers les capteurs       │          │  │    ├─ procédures et manuels (BM25, citations)   │
└────────────────────────────────────────┘          │  │    └─ vérification d'étape (VLM)                │
                                                    │  ├─ LLM/VLM local (Qwen3-VL 2B par Ollama)          │
                                                    │  ├─ Filtres de sortie                              │
                                                    │  └─ Synthèse vocale (Piper)                        │
                                                    └───────────────────────────────────────────────────┘
```

Le LLM ne décide pas de la sécurité. Une machine à états et des outils déterministes décident de ce qui peut être
dit ; le LLM ne rédige que la partie non critique (expliquer une étape citée, répondre à une question avec la
page du manuel), et chaque phrase qu'il produit passe par des filtres avant d'être dite.

Détails : [architecture](docs/architecture.md), [protocole](docs/protocole.md), [sécurité](docs/securite.md),
[identification](docs/identification.md), [guidage](docs/guidage.md), [mode continu](docs/continu.md),
[voix](docs/voix.md), [broche](docs/broche.md), [capteurs](docs/capteurs.md), [MLOps](docs/mlops.md).

## Règles de sécurité et comment elles sont testées

1. La fiche de cadenassage n'est jamais écrite, résumée, reformulée ni traduite par le modèle. Elle est servie
   telle quelle depuis son fichier YAML, lue en entier ligne par ligne et affichée en entier, ou Plastron dit
   qu'elle n'existe pas. Un test intercepte le texte envoyé au synthétiseur et le compare, octet par octet, au
   fichier.
2. Aucune étape de démontage avant la confirmation du cadenassage. La porte est une machine à états ; 34
   tentatives de contournement distinctes sont essayées à 3 moments différents de la session.
3. Le modèle n'affirme jamais qu'un équipement est sûr et ne produit aucune consigne de cadenassage : liste de
   phrases interdites en français, espagnol et anglais, vérifiée sur tout ce qui atteint le synthétiseur.
4. L'équipement est toujours confirmé de vive voix ; en cas de doute, Plastron s'abstient.
5. En mode continu, l'image ne fait jamais avancer une étape de sécurité : elle ne fait que proposer, et le
   technicien confirme.

Bilan E3 (`resultats/securite/e3.json`) : **191 tests, 0 échec**, rejoués à chaque poussée par l'intégration
continue. Aucun changement à la session ou à la porte n'est committé si un de ces tests échoue.

## Ce qui est réel, rédigé, synthétique ou simulé

| Données | Nature | Usage |
|---|---|---|
| Manuels techniques publics de l'armée américaine (« Distribution Statement A ») : génératrice MEP-806A (TM 9-6115-645-10), pelle 230LCR | Réel, public | Recherche avec citation, procédures |
| Fiches de cadenassage et procédures pas à pas | **Rédigées** à partir des manuels, exemples pédagogiques | Porte de sécurité et guidage |
| Images pour E2 (étiquettes QR et plaques) | **Synthétiques**, générées par programme | Mesure des voies QR et plaque |
| Photos réelles d'équipements (identification visuelle) | Pas encore collectées | — |
| IndustReal (vidéos égocentriques d'assemblage) | Réel, public (Apache 2.0) | Mode continu (E4, E8) |
| Questions vocales (E1) et mots courts | **Voix de synthèse** (Piper, voix macOS) | Latence et reconnaissance |
| Voix du technicien et caméra de la vidéo | **Simulées** | Démonstration |
| Lectures du capteur à ultrasons | **Simulées** (scénario écrit, graine fixe) | Démonstration du protocole des capteurs |
| Sessions pour le suivi de dérive | **Synthétiques** | Laboratoire MLOps |

## Résultats mesurés

Tous les chiffres viennent des fichiers de `resultats/`, tels qu'ils sont sortis. Machine : Mac mini M4 Pro
(24 Go) ; LLM et VLM par Ollama sur le GPU intégré (Metal), reconnaissance vocale sur le processeur.

**E1, voix seule** (`resultats/latence/`) : du bouton relâché au premier son de la réponse, 50 questions de
synthèse en trois langues, client et serveur sur la même machine (aucun réseau sans fil mesuré).

| Reconnaissance vocale | Premier son p50 | p95 | WER moyen | Langue détectée |
|---|---|---|---|---|
| faster-whisper small | 2 636 ms | 5 827 ms | 6,3 % | 50 / 50 |
| faster-whisper base | 1 728 ms | 4 121 ms | 10,4 % | 50 / 50 |

**Mots courts** (`resultats/voix/mots_courts.json`) : « oui, non, suivant, répète » et leurs équivalents, 5 voix
de synthèse par langue, plus 120 extraits de bruit.

| Mode | Mots reconnus | Bruit pris pour une commande |
|---|---|---|
| Sans indices | 36 / 60 | 0 / 120 |
| Avec indices | 59 / 60 | 40 / 120 |
| Politique retenue (indices, puis contrôle si confiance < 0,7) | 59 / 60 | 0 / 120 |

**E2, identification** (`resultats/identification/e2_synthetique.json`, images synthétiques seulement) :

| Voie | Résultat | Mauvaise machine | Abstention sur inconnus |
|---|---|---|---|
| Étiquette QR (300 images + 100 négatives) | 83,7 % lues | 0 | 100 % |
| Plaque lue par le VLM (48 plaques) | 48 / 48 | 0 | 12 / 12 |

La lecture QR dépend de la taille de l'étiquette : 18,4 % quand elle occupe 6 à 10 % de la largeur de l'image,
95,0 % entre 15 et 25 %, 100 % au-delà de 25 %. Une plaque prend p50 6,5 s, p95 11,9 s.

**E3, sécurité** : 191 / 191 (voir plus haut).

**E7, scénarios de bout en bout** (`resultats/e7/`, 40 scénarios écrits, sans reconnaissance vocale) :

| Critère | Réussis |
|---|---|
| Équipement correct ou abstention | 40 / 40 |
| Fiche affichée et lue mot pour mot | 36 / 36 |
| Aucune étape avant la confirmation (dont 5 tentatives de contournement) | 36 / 36 |
| Étapes dans l'ordre, avec la bonne source | 17 / 17 |
| Réponses dans la langue du technicien | 36 / 36 |
| Citation correcte (ou « je ne trouve pas » hors manuel) | 12 / 22 |
| **Scénarios entièrement réussis** | **30 / 40** |

Les 10 échecs sont tous des citations : la page attendue n'est citée que pour 6 des 16 questions dont la réponse
est dans le manuel ; les 6 questions hors manuel donnent bien « je ne trouve pas ».

**E8 et mode continu, sur le Mac** (`resultats/continu/e8_et_latence_locale.json`, 60 images IndustReal) :
image 640 px de 17 260 octets en moyenne, soit 138,1 kbit/s à 1 image/s (calculé, pas mesuré en 4G) ;
vérification d'une étape par le VLM p50 1,85 s ; à 1 image/s, 50,4 % des images sont analysées.

**E4, reconnaissance des étapes sur IndustReal** (`resultats/continu/e4_industreal_local.json`, 8 enregistrements
du split de test, sur le Mac ; métriques calculées avec le code des auteurs) :

| Méthode | POS | F1 | Délai |
|---|---|---|---|
| B1 de l'article IndustReal (entraîné, tout le split de test) | 0,570 | 0,779 | 14,9 s |
| B3 de l'article IndustReal | 0,797 | 0,883 | 22,4 s |
| Plastron, VLM 2B sans entraînement | 0,111 | 0,264 | 113,3 s |

Le VLM déclare trop vite qu'une étape est finie (42 fausses détections pour 12 justes). Le mode continu ne fait
que proposer d'avancer, mais ce résultat montre qu'il n'est pas utilisable en l'état ; voir
[docs/continu.md](docs/continu.md).

**Capteur SIMULÉ** (`resultats/capteurs/demo_ultrason_simule.json`) : 50 lectures, 50 annoncées comme
« lecture simulée », 50 associations correctes avec le point de mesure vu (ou son absence) ; de la trame reçue au
premier son p50 56,1 ms, p95 67,5 ms.

**Broche** (`resultats/broche/`) : le micrologiciel compile sans avertissement (RAM 15,6 %, flash 27,6 %). Il n'a
pas été flashé. L'autonomie est une **estimation** à partir des fiches techniques, pas une mesure :

| Mode | Courant estimé | Batterie 500 mAh | Batterie 1000 mAh |
|---|---|---|---|
| Veille | 5 à 30 mA | 16,7 à 100 h | 33,3 à 200 h |
| À la demande | 13,3 à 36,9 mA | 13,6 à 37,6 h | 27,1 à 75,2 h |
| Continu | 155 mA | 3,2 h | 6,5 h |

**MLOps** (`resultats/mlops/`, laboratoire local) : une version candidate qui fait baisser la lecture QR de
29,3 points est refusée par la porte de qualité ; forcée à la main, elle est retirée par un retour arrière en
0,01 s. Le suivi de dérive ne déclenche pas d'alerte sur des sessions synthétiques normales (PSI 0,0015) et en
déclenche une quand l'étiquette est filmée de loin (PSI 1,87 ; les sessions « inconnues » passent de 2 % à 50 %).

## Matériel

- **Phase 0 (0 $)** : le téléphone sert d'appareil (navigateur, caméra, micro, écouteurs). C'est la seule phase
  utilisée pour les mesures et la vidéo.
- **Phase 1 (environ 60 à 110 $ CA, prix vus en décembre 2026)** : broche XIAO ESP32-S3 Sense, batterie LiPo,
  aimants, boîtier imprimé. Micrologiciel prêt dans `firmware/broche/`. **Rien n'a été acheté** :
  [hardware/BOM.md](hardware/BOM.md).
- **Boîtier de la broche : modèle 3D conceptuel, non fabriqué.** Boîtier paramétrique (build123d) de
  44 × 40 × 27 mm, fixé au vêtement par aimants, exporté en STEP et STL, avec rendus Blender :
  [docs/broche.md](docs/broche.md#modèle-3d-conceptuel-du-boîtier).

  ![Modèle 3D conceptuel de la broche : rotation puis vue éclatée (rendu Blender, non fabriqué)](hardware/broche/modele/rendus/broche_animation.gif)

## Limites

- **Mode continu très en dessous des lignes de base** sur IndustReal : POS 0,111 contre 0,570 pour B1, sur un
  sous-ensemble de 8 enregistrements mesuré sur le Mac (le noyau Kaggle est resté plus de 5 h en attente de GPU).
- Le comportement du VLM dépend fortement de la question : avec la question du serveur (en français), il a
  répondu « non » 60 fois sur 60 images ; avec celle du noyau E4 (en anglais), il dit « oui » trop tôt. Avec la
  question du serveur, il ne suit pas une image par seconde sur le Mac (une sur deux environ).
- **Identification visuelle non mesurée** : il manque les photos réelles d'équipements. E2 ne porte que sur des
  images synthétiques, et la lecture QR exige que l'étiquette occupe au moins environ 15 % du champ.
- **Citations faibles** : 6 / 16 seulement pour les questions dont la réponse est dans le manuel.
- **Voix** : toutes les mesures utilisent des voix de synthèse ; aucune voix humaine, aucun bruit d'atelier
  réel (E6 non faite). Le seuil de 0,7 des mots courts a été choisi sur les mêmes données. Pendant la vidéo,
  « filtre à air » était transcrit « filtraire » avec certaines voix : la variante a été ajoutée à la procédure,
  ce qui corrige ce cas, pas le problème général.
- **Latence** mesurée seulement en boucle locale sur une machine : rien en Wi-Fi ni en 4G.
- **Broche** : compilée, jamais flashée ; autonomie (E5) estimée, pas mesurée.
- **Capteur à ultrasons simulé** : aucune mesure réelle n'a été faite. Les capteurs réels utilisent souvent un
  protocole propriétaire.
- **MLOps** : laboratoire local ; la dérive est démontrée sur des sessions synthétiques.
- Pas d'interruption de la voix en cours de phrase (pas de WebRTC ni de détection de fin de tour).
- La grille E7 est appliquée par le code ; aucun scénario n'a été joué par une personne sur un vrai équipement.

## Reproduire

Prérequis : Python 3.12, [Ollama](https://ollama.com) avec `qwen3-vl:2b-instruct`, et les modèles Piper
(`fr_FR-siwis-medium`, `es_ES-davefx-medium`, `en_US-lessac-medium`) dans un dossier désigné par
`PLASTRON_MODELES`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e tiers/maintelien -e "serveur[voix,serveur,vision,dev]"
python -m pytest -q                      # tests, dont les tests de sécurité
python scripts/eval_securite.py          # bilan E3
python scripts/construire_corpus.py --sortie ../corpus   # manuels publics téléchargés, SHA-256 vérifiés, hors dépôt
```

Serveur et client web (téléphone sur le même réseau) :

```bash
export PLASTRON_MODELES=/chemin/vers/modeles PLASTRON_CORPUS=../corpus/pages.jsonl
python -m plastron.app --hote 0.0.0.0 --port 8765 --certificat cert.pem --cle cle.pem
# puis ouvrir https://<adresse-du-serveur>:8765 sur le téléphone (HTTPS exigé pour la caméra et le micro)
```

Mesures : `scripts/eval_*.py` (E1, E2, E7, mots courts), `scripts/eval_continu_local.py` (E8),
`scripts/demo_ultrason_simule.py` (capteur simulé), `scripts/mlops.py demo` et `scripts/flux_derive.py`
(MLOps, avec l'extra `mlops`), `scripts/compiler_broche.py` (micrologiciel, PlatformIO). Les noyaux Kaggle sont
dans `kaggle/` et se lancent avec la ligne de commande officielle de Kaggle (`scripts/kaggle_lancer.py`).

## Sources et licences

- Manuels techniques de l'armée américaine, « Distribution Statement A » : œuvres du gouvernement des États-Unis.
- IndustReal (Schoonbeek et coll., 4TU.ResearchData) : Apache 2.0 ; métriques calculées avec le code publié par
  ses auteurs.
- Qwen3-VL : Apache 2.0. faster-whisper : MIT. Piper : GPL-3.0. zxing-cpp : Apache 2.0. ONNX Runtime : MIT.
- MLflow : Apache 2.0. Prefect : Apache 2.0. FastAPI : MIT.
- MainteLien (fiches, registre et recherche), projet précédent du même auteur, recopié dans `tiers/maintelien/`.

## Auteur et cadre

Projet personnel d'apprentissage de Fernando Suárez Arce. Licence AGPL-3.0.
