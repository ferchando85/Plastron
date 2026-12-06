"""Le micrologiciel de la broche parle le même protocole que le téléphone : chaque événement qu'il émet est connu
du serveur, et les types de trames binaires sont les mêmes (lecture du code source, sans matériel)."""
import json
import re
from pathlib import Path

from plastron import protocole as P

SOURCE = Path(__file__).resolve().parents[1] / "firmware" / "broche" / "src"


def test_evenements_de_la_broche_connus_du_serveur():
    code = (SOURCE / "main.cpp").read_text(encoding="utf-8")
    noms = set(re.findall(r'evenement\("([a-z_]+)"', code))
    assert {"bonjour", "debut_parole", "fin_parole", "mode", "batterie"} <= noms
    assert noms <= P.EVENEMENTS
    for nom in noms:
        P.decoder_texte(json.dumps({"type": "evenement", "nom": nom}))


def test_types_de_trames_identiques():
    entete = (SOURCE / "broche.h").read_text(encoding="utf-8")
    valeurs = {k: int(v, 16) for k, v in re.findall(r"TRAME_(\w+) = (0x[0-9A-Fa-f]+)", entete)}
    assert valeurs == {"AUDIO": P.AUDIO, "IMAGE": P.IMAGE, "AUDIO_OUT": P.AUDIO_OUT}
    assert "ECHANTILLONS_TRAME = 320" in entete and "TAUX_MICRO = 16000" in entete
