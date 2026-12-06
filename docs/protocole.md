# Protocole appareil ↔ serveur (version 1)

Une seule connexion WebSocket (`/ws`) par appareil. Le téléphone (phase 0) et la broche ESP32-S3
(phase 1) parlent le même protocole : le serveur ne fait aucune différence entre les deux.
Le code de référence est `serveur/plastron/protocole.py` ; les tests sont dans `tests/test_protocole.py`.

## Trames binaires

Un octet de type, puis la charge utile.

| Type | Nom | Sens | Charge utile |
|---|---|---|---|
| `0x01` | `AUDIO` | appareil → serveur | PCM 16 bits petit-boutiste, mono, 16 kHz ; trames de 20 ms (320 échantillons) conseillées |
| `0x02` | `IMAGE` | appareil → serveur | une image JPEG, 640 × 480 au plus |
| `0x11` | `AUDIO_OUT` | serveur → appareil | entier non signé 32 bits petit-boutiste (fréquence en Hz), puis PCM 16 bits mono |

## Trames texte (JSON)

Chaque message a un champ `type`. Le serveur ajoute `version`.

Appareil → serveur : `{"type": "evenement", "nom": ...}` avec `nom` parmi
`bonjour`, `debut_parole`, `fin_parole`, `double_toucher`, `batterie`, `mode`, `fin_lecture_audio`.
Un événement inconnu est refusé.

Serveur → appareil :

| `type` | Contenu |
|---|---|
| `etat` | état de la connexion ou de la session |
| `transcription` | texte reconnu, langue, confiance |
| `sortie` | texte dit ou affiché, langue, origine (`fiche`, `fixe`, `llm`, `manuel`), genre |
| `fin_tour` | découpage des temps du tour côté serveur (`chrono_ms`) |
| `cmd` | commande à l'appareil (DEL, caméra, mode) |

## Déroulement d'un tour (mode à la demande)

1. Bouton appuyé : `debut_parole`, puis une photo (`IMAGE`) et les trames `AUDIO` pendant qu'on parle.
2. Bouton relâché : une dernière photo, puis `fin_parole`. Le chronomètre de E1 part à cet instant.
3. Le serveur renvoie `transcription`, puis pour chaque phrase une `sortie` suivie de ses trames `AUDIO_OUT`,
   et enfin `fin_tour`.

## Perte de connexion

Si la connexion tombe pendant un tour, l'appareil joue une phrase préenregistrée, stockée sur l'appareil
(« Connexion perdue. Ne poursuivez pas sans la procédure. ») et n'invente rien localement (PLAN, règle 16).

## Sécurité réseau

Le serveur n'est pas exposé à Internet. Le téléphone exige HTTPS pour le micro et la caméra : on utilise un
certificat auto-signé sur le réseau local. Un jeton par appareil est prévu pour la phase 1 (broche).
