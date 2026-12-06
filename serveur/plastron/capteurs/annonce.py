"""Annonce d'une lecture de capteur, associée au point de mesure que voit la caméra.

Le point de mesure est reconnu par son étiquette QR « REPERE-NN » (scénario de démonstration). L'annonce est une phrase
fixe (jamais générée) qui dit toujours que la lecture est simulée quand elle l'est. Si la caméra ne voit pas le
point annoncé par le capteur, Plastron le dit au lieu de deviner.
"""
from __future__ import annotations

import re

from plastron.capteurs.base import Mesure
from plastron.phrases import phrase
from plastron.sorties import Sortie

MOTIF = re.compile(r"^(?:PLASTRON:)?REPERE-(\d{2})$")


def reperes_vus(jpeg: bytes) -> list[int]:
    from plastron.vision.qr import lire_codes

    vues = []
    for texte in lire_codes(jpeg):
        m = MOTIF.match(texte.strip())
        if m and int(m.group(1)) not in vues:
            vues.append(int(m.group(1)))
    return vues


def nombre(x: float, langue: str) -> str:
    texte = f"{x:.1f}"
    return texte if langue == "en" else texte.replace(".", ",")


def annoncer(mesure: Mesure, vues: list[int] | None, langue: str) -> Sortie:
    """`vues` : points de mesure lus sur l'image (None = pas d'image)."""
    repere = int(mesure.details.get("repere", 0))
    meta = {"capteur": True, "simulee": mesure.simulee, "repere": repere, "valeur": mesure.valeur,
            "unite": mesure.unite, "indication": bool(mesure.details.get("indication")), "vues": vues}
    if mesure.qualite == "absente":
        return Sortie(phrase("capteur_sans_lecture", langue), langue, "fixe", genre="capteur", meta=meta)
    cle = "lecture_simulee" if mesure.simulee else "lecture_capteur"
    texte = phrase(cle, langue, n=repere, valeur=nombre(mesure.valeur, langue), unite=mesure.unite)
    if mesure.details.get("indication"):
        texte += " " + phrase("indication_signalee", langue)
    if vues is not None and repere not in vues:
        texte += " " + phrase("repere_non_vu", langue, n=repere)
        meta["association"] = "non_vue"
    else:
        meta["association"] = "vue" if vues else "sans_image"
    return Sortie(texte, langue, "fixe", genre="capteur", meta=meta)
