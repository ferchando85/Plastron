"""Identification de l'équipement, en cascade (PLAN, 6.4) : étiquette QR → plaque (OCR) → visuel → fusion.

La fusion est une règle simple et explicable, pas un modèle : QR > plaque > visuel > parole.
Le résultat est toujours confirmé de vive voix par le technicien (règle 12) ; deux candidats
proches donnent « ambigu » et la session demande lequel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from maintelien.machines import Registre, identifier

from plastron.config import RACINE

FICHIERS_REGISTRE = [RACINE / "tiers" / "maintelien" / "data" / "machines.yaml", RACINE / "data" / "equipements.yaml"]


@dataclass(frozen=True)
class Candidat:
    machine_id: str
    score: float
    voie: str  # qr, plaque, visuel, parole


@dataclass
class ResultatIdentification:
    statut: str  # certain | ambigu | inconnu
    candidats: list[Candidat] = field(default_factory=list)
    details: dict = field(default_factory=dict)

    @property
    def machine_id(self) -> str | None:
        return self.candidats[0].machine_id if self.statut == "certain" else None


def charger_registre(fichiers: list[Path] | None = None) -> Registre:
    """Réunit le registre de MainteLien et celui de Plastron (mêmes champs ; champs en plus ignorés)."""
    modeles, machines = {}, []
    for f in fichiers or FICHIERS_REGISTRE:
        if f.is_file():
            d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            modeles.update(d.get("modeles") or {})
            machines += d.get("machines") or []
    return Registre.model_validate({"modeles": modeles, "machines": machines})


class IdentifieurParole:
    """Repli sans caméra : l'équipement nommé dans la phrase (« GEN-01 », « génératrice 1 »)."""

    def __init__(self, registre: Registre | None = None):
        self.registre = registre or charger_registre()

    def identifier(self, images: list[bytes], texte: str, langue: str = "fr") -> ResultatIdentification:
        ident = identifier(texte or "", self.registre)
        if ident.statut == "identifiee":
            return ResultatIdentification("certain", [Candidat(ident.candidates[0], 1.0, "parole")])
        if ident.statut == "ambigue":
            return ResultatIdentification("ambigu", [Candidat(c, 0.5, "parole") for c in ident.candidates])
        return ResultatIdentification("inconnu")
