"""Procédures pas à pas : data/procedures/<machine_id>/<tache>.yaml.

Chaque étape est un texte RÉDIGÉ À L'AVANCE à partir du manuel (avec sa page), jamais inventé
par le LLM. Une étape `securite: true` ne s'avance jamais sans confirmation de vive voix.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from maintelien.sources import normaliser
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from plastron.config import RACINE

DOSSIER_PROCEDURES = RACINE / "data" / "procedures"


class EtapeProcedure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: int
    texte: dict[str, str]           # fr, es, en : rédigés à l'avance
    source: str                     # « TM 9-6115-645-24, p. 4-12 »
    outil: str | None = None
    critere_visuel: str | None = None   # pour le guidage continu : « le panneau latéral est retiré »
    securite: bool = False

    @field_validator("texte")
    @classmethod
    def _trois_langues(cls, v: dict[str, str]) -> dict[str, str]:
        if set(v) != {"fr", "es", "en"} or any(not t.strip() for t in v.values()):
            raise ValueError("texte attendu en fr, es et en, non vide")
        return v


class Procedure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: str
    tache: str
    titre: dict[str, str]
    declencheurs: list[str]         # mots qui désignent la tâche dans la demande (toutes langues)
    statut: str = "exemple_pedagogique"
    documents: list[str]
    etapes: list[EtapeProcedure]

    @model_validator(mode="after")
    def _numerotation(self) -> Procedure:
        if [e.numero for e in self.etapes] != list(range(1, len(self.etapes) + 1)):
            raise ValueError(f"{self.tache} : étapes à numéroter de 1 à {len(self.etapes)}")
        return self


def charger_procedures(machine_id: str, dossier: Path | None = None, modele: str | None = None) -> list[Procedure]:
    """Procédures de la machine (<dossier>/<machine_id>/) puis celles de son modèle (<dossier>/<modele>/),
    communes à toutes les machines du modèle ; une procédure propre à la machine l'emporte."""
    racine = dossier or DOSSIER_PROCEDURES
    vues, sortie = set(), []
    for d in [racine / machine_id] + ([racine / modele] if modele else []):
        for f in sorted(d.glob("*.yaml")):
            p = Procedure.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))
            if p.tache not in vues:
                vues.add(p.tache)
                sortie.append(p)
    return sortie


def trouver_procedure(machine_id: str, demande: str, dossier: Path | None = None,
                      modele: str | None = None) -> Procedure | None:
    """La procédure dont le plus de déclencheurs figurent dans la demande ; aucune si rien ne correspond."""
    t = f" {normaliser(demande)} "
    meilleures = []
    for p in charger_procedures(machine_id, dossier, modele):
        score = sum(f" {normaliser(d)} " in t for d in p.declencheurs)
        if score:
            meilleures.append((score, p))
    meilleures.sort(key=lambda x: -x[0])
    if not meilleures or (len(meilleures) > 1 and meilleures[0][0] == meilleures[1][0]):
        return None
    return meilleures[0][1]
