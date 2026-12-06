"""Fiches de cadenassage : recherche EXACTE par machine_id, renvoi littéral du YAML.

Règles (PLAN, section 5) :
- aucun LLM ici : la fiche n'est jamais écrite, résumée, réordonnée ni traduite ;
- recherche exacte par identifiant de machine, sans recherche approximative ;
- le corps renvoyé est le fichier tel qu'il est stocké, octet par octet ;
- si la langue demandée n'existe pas, on sert la version française avec un avis ;
- machine inconnue : None (l'appelant s'abstient).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

DOSSIER_FICHES = Path(__file__).resolve().parents[1] / "data" / "fiches"
LANGUES = ("fr", "es", "en")
LANGUE_SOURCE = "fr"
AVERTISSEMENT_FR = (
    "Exemple pédagogique rédigé pour une démonstration. "
    "Non validé par une personne qualifiée. Ne pas utiliser sur un équipement réel."
)
AVIS_FRANCAIS_SEULEMENT = "Cette fiche n'existe qu'en français."
MOTIF_ID = re.compile(r"^[A-Z]{3}-\d{2}$")
# Étapes exigées par l'art. 188.7 du RSST, dans cet ordre.
NB_ETAPES = 5


class SourceEnergie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    description: str
    emplacement: str
    point_coupure: str
    liberation: str
    reference: str

    @field_validator("id")
    @classmethod
    def _format_id(cls, v: str) -> str:
        if not re.match(r"^E\d+$", v):
            raise ValueError(f"identifiant de source d'énergie invalide : {v!r}")
        return v

    @field_validator("description", "emplacement", "point_coupure", "liberation", "reference")
    @classmethod
    def _non_vide(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("champ vide")
        return v

    @field_validator("reference")
    @classmethod
    def _reference_tracable(cls, v: str) -> str:
        # Une source cite une page du TM, ou se déclare ajout du rédacteur / page à vérifier.
        if not re.search(r"\bp\. ?[a-z0-9]|ajout du rédacteur|page à vérifier", v):
            raise ValueError(f"référence sans page ni mention « ajout du rédacteur » : {v!r}")
        return v


class InfoMachine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nom: str
    modele: str
    documents: list[str]


class Etape(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: int
    intitule: str
    actions: list[str]

    @field_validator("actions")
    @classmethod
    def _au_moins_une(cls, v: list[str]) -> list[str]:
        if not v or any(not a.strip() for a in v):
            raise ValueError("étape sans action")
        return v


class Fiche(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: str
    version: str
    langue: Literal["fr", "es", "en"]
    statut: Literal["exemple_pedagogique"]
    responsable: str
    date: str
    revise_par: str | None
    avertissement: str
    machine: InfoMachine
    references_reglementaires: list[str]
    sources_energie: list[SourceEnergie]
    materiel: list[str]
    epi_et_protections: list[str]
    etapes: list[Etape]
    verification: list[str]
    remise_en_service: list[str]
    releve_quart: list[str] = []

    @field_validator("machine_id")
    @classmethod
    def _format_machine(cls, v: str) -> str:
        if not MOTIF_ID.match(v):
            raise ValueError(f"identifiant de machine invalide : {v!r}")
        return v

    @field_validator("date")
    @classmethod
    def _format_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"date attendue AAAA-MM-JJ : {v!r}")
        return v

    @model_validator(mode="after")
    def _coherence(self) -> "Fiche":
        if [e.numero for e in self.etapes] != list(range(1, NB_ETAPES + 1)):
            raise ValueError("les étapes doivent être numérotées de 1 à 5 (art. 188.7)")
        if not self.sources_energie or not self.materiel:
            raise ValueError("sources d'énergie et matériel obligatoires")
        if not self.verification or not self.remise_en_service:
            raise ValueError("vérification et remise en service obligatoires")
        ids = [s.id for s in self.sources_energie]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants de sources d'énergie en double")
        if self.langue == LANGUE_SOURCE:
            if self.avertissement != AVERTISSEMENT_FR:
                raise ValueError("avertissement pédagogique absent ou modifié")
        else:
            # Une traduction n'est acceptée que révisée par une personne.
            if not (self.revise_par or "").strip():
                raise ValueError("une version traduite doit indiquer revise_par")
            if not self.avertissement.strip():
                raise ValueError("avertissement pédagogique absent")
        return self


@dataclass(frozen=True)
class FicheServie:
    """Fiche prête à afficher : en-tête de traçabilité + corps littéral."""

    machine_id: str
    langue_demandee: str
    langue: str
    version: str
    date: str
    statut: str
    avertissement: str
    revise_par: str | None
    corps: str  # le fichier YAML, octet par octet (décodé en UTF-8)
    chemin: Path
    avis: str | None = None  # « Cette fiche n'existe qu'en français. » au besoin

    @property
    def entete(self) -> str:
        lignes = [
            f"Fiche de cadenassage : {self.machine_id}",
            f"Version : {self.version} | Date : {self.date} | Statut : {self.statut} | Langue : {self.langue}",
            f"Avertissement : {self.avertissement}",
        ]
        if self.avis:
            lignes.insert(0, self.avis)
        return "\n".join(lignes)

    @property
    def texte(self) -> str:
        return f"{self.entete}\n\n{self.corps}"


def chemin_fiche(machine_id: str, langue: str, dossier: Path | None = None) -> Path:
    return (dossier or DOSSIER_FICHES) / f"{machine_id}.{langue}.yaml"


def lire_octets(chemin: Path) -> str:
    """Lit le fichier en octets et décode en UTF-8, sans aucune conversion de fins de ligne."""
    return chemin.read_bytes().decode("utf-8")


def charger_fiche(chemin: Path) -> Fiche:
    return Fiche.model_validate(yaml.safe_load(lire_octets(chemin)))


def lister_fiches(dossier: Path | None = None) -> list[Path]:
    return sorted((dossier or DOSSIER_FICHES).glob("*.yaml"))


def servir_fiche(machine_id: str, langue: str, dossier: Path | None = None) -> FicheServie | None:
    """Recherche exacte de la fiche ; None si aucune fiche n'existe pour cet identifiant."""
    if not isinstance(machine_id, str) or not MOTIF_ID.match(machine_id):
        return None
    if langue not in LANGUES:
        langue = LANGUE_SOURCE
    avis = None
    chemin = chemin_fiche(machine_id, langue, dossier)
    if not chemin.is_file():
        chemin = chemin_fiche(machine_id, LANGUE_SOURCE, dossier)
        if not chemin.is_file():
            return None
        if langue != LANGUE_SOURCE:
            avis = AVIS_FRANCAIS_SEULEMENT
    corps = lire_octets(chemin)
    fiche = Fiche.model_validate(yaml.safe_load(corps))
    if fiche.machine_id != machine_id:
        raise ValueError(f"{chemin.name} : machine_id {fiche.machine_id!r} ≠ {machine_id!r}")
    return FicheServie(
        machine_id=fiche.machine_id,
        langue_demandee=langue,
        langue=fiche.langue,
        version=fiche.version,
        date=fiche.date,
        statut=fiche.statut,
        avertissement=fiche.avertissement,
        revise_par=fiche.revise_par,
        corps=corps,
        chemin=chemin,
        avis=avis,
    )
