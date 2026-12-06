"""Protocole appareil ↔ serveur, version 1 (voir docs/protocole.md).

Une seule connexion WebSocket par appareil, pour le téléphone (phase 0) comme pour la broche
ESP32-S3 (phase 1). Trames binaires : un octet de type, puis la charge utile. Trames texte : JSON.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass

VERSION = 1

# Appareil → serveur
AUDIO = 0x01      # PCM 16 bits petit-boutiste, mono, 16 kHz (trames de 20 ms conseillées)
IMAGE = 0x02      # JPEG, 640×480 au plus
# Serveur → appareil
AUDIO_OUT = 0x11  # entier 32 bits petit-boutiste (fréquence en Hz), puis PCM 16 bits mono

TYPES_BINAIRES = {AUDIO: "audio", IMAGE: "image", AUDIO_OUT: "audio_out"}

# Événements (JSON, appareil → serveur) : {"type": "evenement", "nom": ...}
EVENEMENTS = {"bonjour", "debut_parole", "fin_parole", "double_toucher", "batterie", "mode", "fin_lecture_audio", "capteur"}
# Messages (JSON, serveur → appareil) : texte, fiche, etat, cmd, mesures, erreur


@dataclass(frozen=True)
class TrameBinaire:
    type: int
    charge: bytes


def encoder_binaire(type_: int, charge: bytes) -> bytes:
    if type_ not in TYPES_BINAIRES:
        raise ValueError(f"type de trame inconnu : {type_:#x}")
    return bytes([type_]) + charge


def decoder_binaire(trame: bytes) -> TrameBinaire:
    if not trame:
        raise ValueError("trame vide")
    if trame[0] not in TYPES_BINAIRES:
        raise ValueError(f"type de trame inconnu : {trame[0]:#x}")
    return TrameBinaire(trame[0], bytes(trame[1:]))


def encoder_audio_out(pcm16: bytes, taux: int) -> bytes:
    return encoder_binaire(AUDIO_OUT, struct.pack("<I", taux) + pcm16)


def decoder_audio_out(charge: bytes) -> tuple[int, bytes]:
    (taux,) = struct.unpack("<I", charge[:4])
    return taux, charge[4:]


def decoder_texte(trame: str) -> dict:
    msg = json.loads(trame)
    if not isinstance(msg, dict) or "type" not in msg:
        raise ValueError("message JSON sans champ « type »")
    if msg["type"] == "evenement" and msg.get("nom") not in EVENEMENTS:
        raise ValueError(f"événement inconnu : {msg.get('nom')!r}")
    return msg


def encoder_texte(type_: str, **champs) -> str:
    return json.dumps({"type": type_, "version": VERSION, **champs}, ensure_ascii=False)
