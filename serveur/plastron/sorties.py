"""Ce que le serveur renvoie à l'appareil pendant un tour de parole."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# Origine du texte : décide des filtres. « fiche » = texte littéral du YAML, jamais modifié ni filtré ;
# « fixe » = phrase écrite à l'avance dans le code ; « llm » = texte généré, toujours filtré.
Origine = Literal["fiche", "fixe", "llm", "manuel"]


@dataclass
class Sortie:
    texte: str
    langue: str
    origine: Origine
    dire: bool = True           # envoyée au synthétiseur
    afficher: bool = True       # affichée à l'écran du téléphone
    genre: str = "reponse"      # reponse, fiche_entete, fiche_ligne, fiche_complete, etape, question, etat
    meta: dict = field(default_factory=dict)
