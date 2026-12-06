"""Contrat des greffons de capteurs (PLAN, section 7).

Un capteur a un identifiant, un type, se connecte, rend des `Mesure` et se décrit en une phrase. Un capteur simulé
le dit lui-même (`simule = True`), et chaque mesure qu'il rend porte la même étiquette : rien en aval ne peut
la confondre avec une mesure réelle.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

Qualite = Literal["bonne", "douteuse", "absente"]


@dataclass(frozen=True)
class Mesure:
    valeur: float
    unite: str
    horodatage: float
    qualite: Qualite
    simulee: bool
    details: dict = field(default_factory=dict)


class Capteur(ABC):
    id: str
    type: str          # ultrason, camera, multimetre, temperature…
    simule: bool

    @abstractmethod
    def connecter(self) -> None: ...

    @abstractmethod
    def lire(self) -> Mesure: ...

    @abstractmethod
    def decrire(self) -> str: ...

    @staticmethod
    def maintenant() -> float:
        return time.time()
