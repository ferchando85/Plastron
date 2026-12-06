"""Trame GATT des capteurs (BLE), décodée par le serveur après passage par le pont Web Bluetooth du téléphone.

Format, 12 octets, petit-boutiste :
  version (u8) | drapeaux (u8 : bit 0 = simulée, bit 1 = indication) | séquence (u16) | repère (u16)
  | valeur (f32) | qualité (u8 : 0 bonne, 1 douteuse, 2 absente) | réservé (u8)

La valeur est en millimètres pour l'ultrason (épaisseur). Le repère est le numéro du point de mesure du scénario.
"""
from __future__ import annotations

import struct

from plastron.capteurs.base import Mesure

VERSION = 1
FORMAT = "<BBHHfBB"
TAILLE = struct.calcsize(FORMAT)
QUALITES = ("bonne", "douteuse", "absente")
SIMULEE, INDICATION = 0x01, 0x02


def encoder(mesure: Mesure, sequence: int) -> bytes:
    drapeaux = (SIMULEE if mesure.simulee else 0) | (INDICATION if mesure.details.get("indication") else 0)
    return struct.pack(FORMAT, VERSION, drapeaux, sequence & 0xFFFF, int(mesure.details.get("repere", 0)),
                       mesure.valeur, QUALITES.index(mesure.qualite), 0)


def decoder(trame: bytes, horodatage: float, unite: str = "mm") -> tuple[int, Mesure]:
    if len(trame) != TAILLE:
        raise ValueError(f"trame de capteur de {len(trame)} octets, {TAILLE} attendus")
    version, drapeaux, sequence, repere, valeur, qualite, _ = struct.unpack(FORMAT, trame)
    if version != VERSION:
        raise ValueError(f"version de trame inconnue : {version}")
    if qualite >= len(QUALITES):
        raise ValueError(f"qualité inconnue : {qualite}")
    mesure = Mesure(round(valeur, 3), unite, horodatage, QUALITES[qualite], bool(drapeaux & SIMULEE),
                    {"repere": repere, "indication": bool(drapeaux & INDICATION)})
    return sequence, mesure
