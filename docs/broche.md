# Broche ESP32-S3 (étape 6)

**Aucune carte n'a été achetée.** Le micrologiciel est écrit et compilé, mais il n'a jamais tourné sur du
matériel. Les mesures E1 et E5 sur la broche restent à faire ; en attendant, tout ce qui a été mesuré l'a été
avec le téléphone (phase 0).

## Micrologiciel

`firmware/broche/` (PlatformIO, cadre Arduino, carte XIAO ESP32-S3 Sense) :

- toucher maintenu sur l'entrée tactile D0 = parler : `debut_parole`, photo JPEG 640 × 480, trames PCM 16 bits
  16 kHz de 20 ms, puis au relâchement une photo et `fin_parole` ;
- double toucher = bascule du guidage continu (une photo par seconde) ;
- DEL de la carte : clignote tant que le serveur n'est pas joint, allumée pendant la parole ;
- tension de batterie par un pont diviseur sur D1, envoyée chaque minute (`batterie`) ;
- WebSocket sécurisé vers `/ws`, même protocole que le téléphone (`docs/protocole.md`).

Le son de retour passe par le téléphone et ses écouteurs : l'ESP32-S3 n'a pas de Bluetooth classique et ne peut
pas se relier à des écouteurs Bluetooth ordinaires. Le réseau et l'adresse du serveur vont dans
`src/plastron_config.h`, ignoré par git (modèle : `plastron_config.exemple.h`).

`tests/test_broche_protocole.py` vérifie, à partir du code source, que chaque événement émis par la broche est
connu du serveur et que les types de trames sont les mêmes.

## Compilation

`python scripts/compiler_broche.py` → `resultats/broche/compilation.json` : espressif32 6.9.0, cœur Arduino-ESP32
2.0.17 (paquet 3.20017), 0 avertissement ; RAM statique 51 176 octets (15,6 %), mémoire flash 924 149 octets (27,6 %).
La compilation ne prouve pas que la caméra, le micro ou l'entrée tactile fonctionnent : il faut la carte.

## Budget énergétique (estimation, pas une mesure)

`python scripts/budget_energie.py` → `resultats/broche/budget_energie_estime.json`, à partir des courants publiés
pour la carte (diffusion caméra environ 155 mA) et d'hypothèses écrites dans le script :

| Mode | Courant estimé | Autonomie estimée, 500 mAh | 1000 mAh |
|---|---|---|---|
| Veille, Wi-Fi associé | 5 à 30 mA | 16,7 à 100 h | 33,3 à 200 h |
| À la demande, 20 questions/h | 13,3 à 36,9 mA | 13,6 à 37,6 h | 27,1 à 75,2 h |
| Guidage continu, 1 image/s | 155 mA | 3,2 h | 6,5 h |

Lecture : un quart de travail de 8 h en guidage continu demanderait plus de 1000 mAh avec cette carte ; le mode
à la demande est celui qui rend une petite broche réaliste. La mesure E5 remplacera ces estimations.

## Ce qu'il faut pour aller plus loin

L'achat de la phase 1 (`hardware/BOM.md`, environ 60 à 110 $ CA) n'a pas encore été fait. Ensuite : flasher, régler
le seuil tactile, mesurer E1 (toucher relâché → premier son) et E5 (wattmètre USB, trois modes).

## Phase 2 : conception de référence (non fabriquée)

ESP32-S31 (Wi-Fi 6, Bluetooth classique et LE Audio, interface caméra, JPEG matériel), deux micros MEMS, module
LTE Cat 1 bis, batterie de 1000 à 1500 mAh. Au Canada, un appareil radio portable qui combine plusieurs
émetteurs doit être homologué comme produit complet (ISED, dont l'exposition RF), en plus de l'homologation de
l'opérateur cellulaire : c'est une des raisons pour lesquelles le projet s'arrête au prototype.

## Modèle 3D conceptuel du boîtier

**Modèle conceptuel, non fabriqué.** Rien n'a été imprimé ni assemblé ; les cotes des composants viennent des
fiches techniques publiques et sont à recontrôler sur les pièces réelles.

![Broche, vue trois quarts](../hardware/broche/modele/rendus/broche_trois_quarts.jpg)
![Broche, vue éclatée](../hardware/broche/modele/rendus/broche_eclatee.jpg)

Animation (14 s) : [broche_animation.mp4](../hardware/broche/modele/rendus/broche_animation.mp4).

- `hardware/broche/modele/broche.py` (build123d, paramétrique) produit trois pièces imprimables en STEP et STL :
  le boîtier avant (fenêtre de l'objectif, conduit de la DEL, trou du micro, zone tactile gravée, passage USB-C),
  le couvercle arrière et la plaque portée sous le vêtement, tenue par quatre aimants 10 × 3 mm de chaque côté.
- Il écrit `hardware/broche/modele/sortie/cotes.json` : encombrement porté 44 × 40 × 27 mm, 18,29 cm³ de
  plastique, et des contrôles géométriques (la batterie et la carte tiennent dans le boîtier ; empilement interne
  de 20,5 mm pour 21,4 mm disponibles). Ces contrôles portent sur le modèle, pas sur un objet réel.
- `hardware/broche/modele/rendu.py` (Blender, en mode sans fenêtre) produit les vues fixes et l'animation
  (rotation puis vue éclatée) à partir des STL.

```bash
python hardware/broche/modele/broche.py                    # demande build123d
blender -b -P hardware/broche/modele/rendu.py -- --sortie rendus/
blender -b -P hardware/broche/modele/rendu.py -- --sortie animation/ --animation
```
