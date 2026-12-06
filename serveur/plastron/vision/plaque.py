"""Lecture de la plaque du fabricant ou de l'étiquette d'actif par le modèle vision-langage (Qwen3-VL).

Le VLM ne fait que TRANSCRIRE le texte visible ; la correspondance avec le registre est faite
ici, par des règles : identifiant d'actif > numéro de série > modèle.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field

from maintelien.sources import normaliser

CONSIGNE = ("Transcris exactement le texte lisible sur la plaque signalétique ou l'étiquette de l'équipement "
            "dans l'image. Réponds uniquement en JSON : {\"fabricant\": \"\", \"modele\": \"\", "
            "\"numero_serie\": \"\", \"autres\": \"\"}. Laisse un champ vide s'il n'est pas lisible. "
            "N'invente rien.")
MOTIF_ID = re.compile(r"(?<![A-Z0-9])([A-Z]{3})[- ]?(\d{2})(?![0-9])")


@dataclass
class LecturePlaque:
    brut: str
    champs: dict = field(default_factory=dict)

    @property
    def texte(self) -> str:
        return " ".join(str(v) for v in self.champs.values() if v) or self.brut


def lire(llm, jpeg: bytes) -> LecturePlaque:
    brut, _ = llm.completer([{"role": "user", "content": CONSIGNE}], [base64.b64encode(jpeg).decode()])
    m = re.search(r"\{.*\}", brut, re.S)
    champs = {}
    if m:
        try:
            champs = {k: str(v) for k, v in json.loads(m.group(0)).items()}
        except json.JSONDecodeError:
            champs = {}
    return LecturePlaque(brut, champs)


def _compact(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normaliser(t))


def correspondre(lecture: LecturePlaque, fiches_id: dict) -> tuple[list[str], str]:
    """`fiches_id` : machine_id → {"modele_plaque": [...], "numeros_serie": [...]}. Rend (candidats, règle)."""
    texte = lecture.texte.upper()
    ids = [f"{a}-{n}" for a, n in MOTIF_ID.findall(texte)]
    ids = [i for i in dict.fromkeys(ids) if i in fiches_id]
    if ids:
        return ids, "identifiant"
    compact = _compact(lecture.texte)
    series = [m for m, f in fiches_id.items() if any(_compact(s) and _compact(s) in compact for s in f.get("numeros_serie", []))]
    if series:
        return series, "numero_serie"
    modeles = [m for m, f in fiches_id.items() if any(_compact(s) and _compact(s) in compact for s in f.get("modele_plaque", []))]
    if modeles:
        return modeles, "modele"
    return [], ""
