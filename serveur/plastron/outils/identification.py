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


FICHIER_PLAQUES = RACINE / "data" / "equipements.yaml"


def charger_plaques(fichier: Path = FICHIER_PLAQUES) -> dict:
    """machine_id → {"modele_plaque": [...], "numeros_serie": [...]} (section `plaques` de data/equipements.yaml)."""
    if not fichier.is_file():
        return {}
    return (yaml.safe_load(fichier.read_text(encoding="utf-8")) or {}).get("plaques") or {}


@dataclass
class Seuils:
    """Seuils de la voie visuelle (provisoires : à recalibrer sur les photos D3)."""

    visuel_min: float = 0.55   # similarité cosinus minimale du premier candidat
    visuel_marge: float = 0.05  # écart minimal entre le premier et le deuxième
    largeur_qr: int | None = None  # réduire l'image à cette largeur avant la lecture QR (None = telle quelle)


class IdentifieurCascade:
    """QR → plaque (VLM) → visuel → parole, avec une règle de fusion lisible.

    Chaque voie est facultative : sans LLM la plaque est sautée, sans index la voie visuelle aussi.
    La phrase du technicien sert à départager des candidats ambigus, jamais à imposer un équipement
    que l'image contredit (QR ou plaque).
    """

    def __init__(self, registre: Registre | None = None, llm=None, encodeur=None, index=None,
                 plaques: dict | None = None, seuils: Seuils | None = None):
        self.registre = registre or charger_registre()
        self.llm, self.encodeur, self.index = llm, encodeur, index
        self.plaques = charger_plaques() if plaques is None else plaques
        self.seuils = seuils or Seuils()
        self.parole = IdentifieurParole(self.registre)
        self.connus = {m.id for m in self.registre.machines}

    # Chaque voie rend une liste de candidats (vide = rien de lu).
    def voie_qr(self, jpeg: bytes) -> list[Candidat]:
        from plastron.vision.qr import identifiants

        return [Candidat(i, 1.0, "qr") for i in identifiants(jpeg, self.seuils.largeur_qr) if i in self.connus]

    def voie_plaque(self, jpeg: bytes) -> tuple[list[Candidat], dict]:
        if self.llm is None or not self.plaques:
            return [], {}
        from plastron.vision.plaque import correspondre, lire

        lecture = lire(self.llm, jpeg)
        ids, regle = correspondre(lecture, self.plaques)
        score = {"identifiant": 0.95, "numero_serie": 0.9, "modele": 0.6}.get(regle, 0.0)
        return [Candidat(i, score, "plaque") for i in ids if i in self.connus], {"plaque": lecture.champs, "regle": regle}

    def voie_visuelle(self, jpeg: bytes) -> tuple[list[Candidat], dict]:
        if self.encodeur is None or self.index is None:
            return [], {}
        classement = self.index.classer(self.encodeur.encoder(jpeg))
        if not classement:
            return [], {}
        (_, s1), s2 = classement[0], (classement[1][1] if len(classement) > 1 else -1.0)
        details = {"visuel": [(m, round(s, 4)) for m, s in classement[:3]]}
        if s1 < self.seuils.visuel_min:
            return [], details | {"visuel_motif": "sous_le_seuil"}
        proches = [Candidat(m, s, "visuel") for m, s in classement if s1 - s < self.seuils.visuel_marge]
        return proches, details | ({"visuel_motif": "marge_faible"} if s1 - s2 < self.seuils.visuel_marge else {})

    def identifier(self, images: list[bytes], texte: str = "", langue: str = "fr") -> ResultatIdentification:
        details: dict = {}
        for jpeg in images:
            for voie in (self.voie_qr, self.voie_plaque, self.voie_visuelle):
                sortie = voie(jpeg)
                candidats, d = sortie if isinstance(sortie, tuple) else (sortie, {})
                details.update(d)
                if candidats:
                    return self._trancher(candidats, texte, langue, details)
        if texte:
            r = self.parole.identifier([], texte, langue)
            r.details = details
            return r
        return ResultatIdentification("inconnu", details=details)

    def _trancher(self, candidats: list[Candidat], texte: str, langue: str, details: dict) -> ResultatIdentification:
        details = details | {"voie": candidats[0].voie}
        if len(candidats) == 1:
            return ResultatIdentification("certain", candidats, details)
        if texte:  # la parole départage seulement parmi ce que l'image propose
            nomme = self.parole.identifier([], texte, langue)
            retenus = [c for c in candidats if nomme.statut == "certain" and c.machine_id == nomme.candidats[0].machine_id]
            if retenus:
                return ResultatIdentification("certain", retenus, details | {"departage": "parole"})
        return ResultatIdentification("ambigu", candidats, details)
