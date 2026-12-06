"""Capteur d'épaisseur à ultrasons SIMULÉ (données synthétiques, D8).

Aucune mesure réelle : les lectures suivent un scénario écrit à l'avance. Dix points de mesure, épaisseur nominale
12,0 mm ; les points 3 et 7 portent une « indication » synthétique et une épaisseur réduite. Le bruit est
tiré d'un générateur à graine fixe, donc la démonstration est reproductible.
"""
from __future__ import annotations

import random

from plastron.capteurs.base import Capteur, Mesure

NOMINALE_MM = 12.0
REPERES = tuple(range(1, 11))
ANOMALIES = {3: 10.4, 7: 9.8}  # point de mesure → épaisseur synthétique (mm)


class UltrasonSimule(Capteur):
    id = "ultrason_simule"
    type = "ultrason"
    simule = True

    def __init__(self, graine: int = 2026, bruit_mm: float = 0.05):
        self.alea = random.Random(graine)
        self.bruit = bruit_mm
        self.connecte = False
        self.repere = REPERES[0]

    def connecter(self) -> None:
        self.connecte = True

    def positionner(self, repere: int) -> None:
        if repere not in REPERES:
            raise ValueError(f"point de mesure inconnu du scénario : {repere}")
        self.repere = repere

    def lire(self) -> Mesure:
        if not self.connecte:
            raise RuntimeError("capteur non connecté")
        base = ANOMALIES.get(self.repere, NOMINALE_MM)
        valeur = round(base + self.alea.gauss(0.0, self.bruit), 2)
        return Mesure(valeur, "mm", self.maintenant(), "bonne", True,
                      {"repere": self.repere, "indication": self.repere in ANOMALIES, "nominale": NOMINALE_MM})

    def decrire(self) -> str:
        return ("Capteur d'épaisseur à ultrasons SIMULÉ : lectures synthétiques d'un scénario écrit à l'avance "
                "(dix points de mesure, épaisseur nominale 12,0 mm). Aucune mesure réelle.")
