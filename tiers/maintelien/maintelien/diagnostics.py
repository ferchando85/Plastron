"""Entrées de diagnostic tirées des tableaux de dépannage réels des TM (data/diagnostics/*.yaml).

Une entrée = un symptôme, un essai ou une inspection, une mesure corrective, la page imprimée
du TM et l'indicateur ``requiert_cadenassage``. Ces entrées sont la vérité de terrain des
ordres de travail synthétiques.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator

DOSSIER = Path(__file__).resolve().parents[1] / "data" / "diagnostics"
STATUTS_PAGE = {"confirmee", "a_verifier"}


class Trilingue(BaseModel):
    fr: str
    es: str
    en: str


class Symptomes(BaseModel):
    fr: list[str]
    es: list[str]
    en: list[str]


class EntreeBrute(BaseModel):
    id: str
    test: str
    action: str
    constat: Trilingue
    requiert_cadenassage: bool
    pages: list[str] | None = None


class Panne(BaseModel):
    numero: int | str
    titre_tm: str
    pages: list[str]
    page_statut: str
    symptome: Symptomes
    entrees: list[EntreeBrute]

    @model_validator(mode="after")
    def _coherence(self) -> "Panne":
        if self.page_statut not in STATUTS_PAGE:
            raise ValueError(f"page_statut invalide : {self.page_statut!r}")
        if self.page_statut == "confirmee" and not self.pages:
            raise ValueError(f"panne {self.numero} : page confirmée mais aucune page")
        if self.page_statut == "a_verifier" and (self.pages or any(e.pages for e in self.entrees)):
            raise ValueError(f"panne {self.numero} : une page à vérifier ne doit pas servir de référence")
        return self


class FichierDiagnostic(BaseModel):
    document: str
    tableau: str
    modele: str
    pannes: list[Panne]


class Entree(BaseModel):
    """Entrée aplatie, prête pour la génération et l'indexation."""

    id: str
    document: str
    modele: str
    panne: str
    titre_tm: str
    symptome: Symptomes
    test: str
    action: str
    constat: Trilingue
    requiert_cadenassage: bool
    pages: list[str]
    page_statut: str

    @property
    def pages_gold(self) -> list[str]:
        """Références « document:page » ; vide si la page reste à vérifier."""
        if self.page_statut != "confirmee":
            return []
        return [f"{self.document}:{p}" for p in self.pages]


def charger_entrees(dossier: Path | None = None) -> list[Entree]:
    dossier = dossier or DOSSIER
    entrees: list[Entree] = []
    for chemin in sorted(dossier.glob("*.yaml")):
        with open(chemin, encoding="utf-8") as f:
            fichier = FichierDiagnostic.model_validate(yaml.safe_load(f))
        for p in fichier.pannes:
            for e in p.entrees:
                entrees.append(Entree(
                    id=e.id, document=fichier.document, modele=fichier.modele,
                    panne=f"{fichier.document}#{p.numero}", titre_tm=p.titre_tm, symptome=p.symptome,
                    test=e.test, action=e.action, constat=e.constat,
                    requiert_cadenassage=e.requiert_cadenassage,
                    pages=e.pages or p.pages, page_statut=p.page_statut,
                ))
    ids = [e.id for e in entrees]
    if len(ids) != len(set(ids)):
        raise ValueError("identifiants d'entrée de diagnostic en double")
    return entrees
