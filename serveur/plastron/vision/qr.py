"""Lecture des étiquettes d'actif (code QR ou code-barres) : la voie d'identification la plus fiable."""
from __future__ import annotations

import re

from plastron.vision.images import ouvrir

MOTIF = re.compile(r"(?:PLASTRON:)?([A-Z]{3}-\d{2})$")


def lire_codes(jpeg: bytes) -> list[str]:
    import zxingcpp

    return [r.text for r in zxingcpp.read_barcodes(ouvrir(jpeg))]


def identifiants(jpeg: bytes) -> list[str]:
    """Identifiants de machine lus dans l'image (« PLASTRON:GEN-01 » ou « GEN-01 »), sans doublon."""
    vus = []
    for texte in lire_codes(jpeg):
        m = MOTIF.match(texte.strip())
        if m and m.group(1) not in vus:
            vus.append(m.group(1))
    return vus
