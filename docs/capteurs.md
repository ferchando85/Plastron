# Capteurs externes (étape 7)

**Démonstration avec un capteur simulé. Aucune mesure réelle n'a été faite.**

## Contrat des greffons

`serveur/plastron/capteurs/base.py` : un capteur a un `id`, un `type` (ultrason, multimètre, température…),
`connecter()`, `lire() -> Mesure(valeur, unite, horodatage, qualite, simulee, details)` et `decrire()`.
Un capteur simulé le déclare (`simule = True`) et chacune de ses mesures porte `simulee = True` : l'annonce
dite au technicien commence alors toujours par « Lecture simulée ».

## Transport

Le capteur parle BLE (GATT). En phase 0, le pont est le téléphone : la page web se connecte au capteur par
Web Bluetooth (Chrome Android, bouton « Capteur »), prend une photo et relaie la trame brute au serveur par le
WebSocket habituel (`{"type": "evenement", "nom": "capteur", "trame": <base64>}`).

Trame GATT (`serveur/plastron/capteurs/ble.py`), 12 octets petit-boutistes : version, drapeaux (simulée,
indication), séquence, repère (numéro du point de mesure), valeur (mm, f32), qualité. Service
`5a1e0001-8c6f-4b3e-9d1a-706c61737472`, caractéristique de mesure `5a1e0002-…` (notification).

## Greffon `ultrason_simule`

`serveur/plastron/capteurs/ultrason_simule.py` : dix points de mesure, épaisseur nominale 12,0 mm ; les points 3 et
7 portent une indication et une épaisseur réduite (10,4 et 9,8 mm). Toutes ces valeurs sont **inventées pour
la démonstration** (données synthétiques D8), avec un bruit gaussien de 0,05 mm à graine fixe.

Le périphérique BLE simulé (`scripts/peripherique_ultrason_simule.py`, bibliothèque `bless`) annonce ce service
et notifie une lecture toutes les cinq secondes.

## Association au point de mesure vu

Chaque point de mesure du scénario porte une étiquette QR `REPERE-NN`. Le serveur lit l'étiquette sur la photo envoyée
juste avant la trame (seule une image reçue depuis la lecture précédente et datant de moins de 3 s compte) :

- étiquette du bon point visible : l'annonce donne le point et la valeur ;
- autre point visible : l'annonce ajoute « Attention : je ne vois pas l'étiquette du point de mesure N » ;
- pas d'image : l'annonce donne la lecture sans association.

Les annonces sont des phrases fixes en FR, ES et EN (`phrases.py`) ; le modèle de langue n'intervient pas.

## Mesures

`python scripts/demo_ultrason_simule.py` joue le rôle du téléphone sur le WebSocket local (synthèse vocale Piper
réelle). Fichiers : `resultats/capteurs/demo_ultrason_simule.json` et `.csv`.

| Mesure | Résultat |
|---|---|
| Lectures jouées | 50 (30 bon point visible, 10 autre point visible, 10 sans image) |
| Annonces qui disent « simulée » | 50 / 50 |
| Indications rendues comme dans le scénario | 50 / 50 |
| Associations correctes | 50 / 50 (30 / 30, 10 / 10, 10 / 10) |
| Délai trame → texte de l'annonce | p50 3,4 ms, p95 3,7 ms |
| Délai trame → premier son | p50 56,1 ms, p95 67,5 ms |

Ces délais sont mesurés sur le Mac mini, entre le client WebSocket de test et le serveur sur la même machine.
Ils ne comprennent ni la liaison BLE, ni le pont Web Bluetooth, ni le réseau du téléphone.

## Limites

- Le capteur, ses valeurs et les indications sont simulés : cela ne montre rien sur une mesure réelle.
- Le chemin radio (périphérique BLE → Web Bluetooth → serveur) est écrit mais **pas encore mesuré** : il faut
  le téléphone. Les 50 / 50 ci-dessus portent sur le décodage, l'association et l'annonce.
- Les vrais appareils d'épaisseur à ultrasons avec Bluetooth utilisent en général des protocoles propriétaires :
  les brancher demanderait la trousse de développement du fabricant. C'est un travail futur.
