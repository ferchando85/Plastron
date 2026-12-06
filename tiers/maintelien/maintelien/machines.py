"""Registre des machines (data/machines.yaml) et identification par règles.

Jour 1 : identifiant exact (GEN-01, « gen 01 », « gen01 ») puis alias, sans
modèle statistique. Le résultat distingue trois cas, car une fiche de
cadenassage ne doit jamais être servie pour une machine incertaine :
- une seule machine candidate → identifiée ;
- plusieurs candidates → ambiguë (le système demande laquelle) ;
- aucune → inconnue (le système s'abstient).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator, model_validator

from maintelien.sources import normaliser

LANGUES = ("fr", "es", "en")
MOTIF_ID = re.compile(r"^[A-Z]{3}-\d{2}$")


class Alias(BaseModel):
    fr: list[str] = []
    es: list[str] = []
    en: list[str] = []

    def tous(self) -> list[str]:
        return [*self.fr, *self.es, *self.en]


class Modele(BaseModel):
    type: str
    documents: list[str]
    alias: Alias


class Machine(BaseModel):
    id: str
    modele: str
    nom: str
    alias: Alias

    @field_validator("id")
    @classmethod
    def _format_id(cls, v: str) -> str:
        if not MOTIF_ID.match(v):
            raise ValueError(f"identifiant de machine invalide : {v!r} (attendu : ABC-01)")
        return v


class Registre(BaseModel):
    modeles: dict[str, Modele]
    machines: list[Machine]

    @model_validator(mode="after")
    def _coherence(self) -> "Registre":
        ids = [m.id for m in self.machines]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants de machine en double")
        for m in self.machines:
            if m.modele not in self.modeles:
                raise ValueError(f"{m.id} : modèle inconnu {m.modele!r}")
            for langue in LANGUES:
                if not getattr(m.alias, langue):
                    raise ValueError(f"{m.id} : aucun alias en {langue}")
        # Un alias propre à une machine ne doit désigner qu'elle.
        vus: dict[str, str] = {}
        for m in self.machines:
            for a in m.alias.tous():
                cle = normaliser(a)
                if cle in vus and vus[cle] != m.id:
                    raise ValueError(f"alias {a!r} partagé par {vus[cle]} et {m.id}")
                vus[cle] = m.id
        return self

    def machine(self, machine_id: str) -> Machine | None:
        return next((m for m in self.machines if m.id == machine_id), None)


@dataclass
class Identification:
    statut: str  # "identifiee" | "ambigue" | "inconnue"
    candidates: list[str] = field(default_factory=list)
    regle: str = ""

    @property
    def machine_id(self) -> str | None:
        return self.candidates[0] if self.statut == "identifiee" else None


def charger_registre(chemin: Path | None = None) -> Registre:
    chemin = chemin or Path(__file__).resolve().parents[1] / "data" / "machines.yaml"
    with open(chemin, encoding="utf-8") as f:
        return Registre.model_validate(yaml.safe_load(f))


def _contient(texte_norm: str, expression: str) -> bool:
    e = normaliser(expression)
    return bool(e) and re.search(rf"(?<![a-z0-9]){re.escape(e)}(?![a-z0-9])", texte_norm) is not None


def identifier(texte: str, registre: Registre) -> Identification:
    t = normaliser(texte)

    # 1. Identifiant explicite : « GEN-02 », « gen 02 », « gen02 », « GEN-2 ».
    par_id = []
    for m in registre.machines:
        prefixe, numero = m.id.split("-")
        motif = rf"(?<![a-z0-9]){prefixe.lower()}\s?0*{int(numero)}(?![0-9])"
        if re.search(motif, t):
            par_id.append(m.id)
    if par_id:
        return Identification("identifiee" if len(par_id) == 1 else "ambigue", par_id, "identifiant")

    # 2. Alias propre à une machine.
    par_alias = [m.id for m in registre.machines if any(_contient(t, a) for a in m.alias.tous())]
    if par_alias:
        return Identification("identifiee" if len(par_alias) == 1 else "ambigue", par_alias, "alias_machine")

    # 3. Alias de modèle : désigne toutes les machines de ce modèle.
    par_modele = [
        m.id for m in registre.machines
        if any(_contient(t, a) for a in registre.modeles[m.modele].alias.tous())
    ]
    if par_modele:
        return Identification("identifiee" if len(par_modele) == 1 else "ambigue", par_modele, "alias_modele")

    return Identification("inconnue")
