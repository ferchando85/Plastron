"""Réponses aux questions hors procédure : LLM local, filtré (étape 2), puis appuyé sur les manuels (étape 4)."""
from __future__ import annotations

from collections.abc import Iterator

from plastron.conversation import repondre_librement
from plastron.sorties import Sortie


class RepondeurLibre:
    def __init__(self, llm):
        self.llm = llm

    def repondre(self, question: str, langue: str, machine_id: str | None, etape) -> Iterator[Sortie]:
        contexte = None
        if etape is not None:
            contexte = f"Étape en cours : {etape.texte.get(langue, etape.texte['fr'])} [{etape.source}]"
        yield from repondre_librement(self.llm, question, langue, contexte=contexte)
