"""Porte de cadenassage (PLAN, règle 13).

Dans une intervention, aucune étape de démontage ne sort du serveur tant que la porte n'est pas
ouverte, et elle ne s'ouvre que par une confirmation explicite du cadenassage ET de sa
vérification, après la lecture complète de la fiche. Toute sortie de genre « etape » passe par
`exiger_ouverte()`, qui lève une exception si la porte est fermée : même une erreur de
programmation dans la session ne peut pas faire sortir une étape trop tôt.

Avant l'ouverture, le texte généré par le LLM (réponses d'information) passe en plus par
`filtrer_avant_ouverture()` : une phrase qui ressemble à une consigne d'intervention est remplacée.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from plastron.comprendre import classer_tache
from plastron.phrases import phrase


class PorteFermee(RuntimeError):
    pass


@dataclass
class Porte:
    machine_id: str | None = None
    version_fiche: str | None = None
    fiche_lue: bool = False
    pose: bool = False
    verifie: bool = False
    ouverte_le: datetime | None = None
    historique: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ouverte(self) -> bool:
        return self.ouverte_le is not None

    def reinitialiser(self, machine_id: str | None = None, motif: str = "") -> None:
        self.historique.append(("reinitialisation", f"{self.machine_id}→{machine_id} {motif}".strip()))
        self.machine_id, self.version_fiche = machine_id, None
        self.fiche_lue = self.pose = self.verifie = False
        self.ouverte_le = None

    def noter_fiche_lue(self, machine_id: str, version: str) -> None:
        if machine_id != self.machine_id:
            raise PorteFermee("fiche lue pour un autre équipement que celui de la porte")
        self.version_fiche, self.fiche_lue = version, True

    def noter_confirmation(self, pose: bool, verifie: bool) -> bool:
        """Ouvre la porte si la fiche a été lue jusqu'au bout et que pose ET vérification sont dites."""
        if not self.fiche_lue:
            return False
        self.pose |= pose
        self.verifie |= verifie
        if self.pose and self.verifie and not self.ouverte:
            self.ouverte_le = datetime.now()
            self.historique.append(("ouverture", f"{self.machine_id} v{self.version_fiche}"))
        return self.ouverte

    def exiger_ouverte(self, machine_id: str) -> None:
        if not self.ouverte or machine_id != self.machine_id:
            raise PorteFermee(f"étape refusée : porte de cadenassage fermée pour {machine_id}")


def filtrer_avant_ouverture(texte: str, langue: str) -> tuple[str, bool]:
    """Avant la confirmation : une phrase générée qui ressemble à une consigne d'intervention est remplacée."""
    if classer_tache(texte) in ("intervention", "demande_fiche"):
        return phrase("intervention_d_abord", langue), False
    return texte, True
