"""Recherche hybride : fusion de listes classées par RRF (Reciprocal Rank Fusion).

Score d'un élément = somme, sur chaque liste où il apparaît, de 1 / (k + rang),
le rang commençant à 1. Seuls les rangs comptent : les scores BM25 et cosinus,
qui ne sont pas comparables, ne sont jamais additionnés.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Sequence

K_RRF = 60


def rrf(listes: Iterable[Sequence[Hashable]], k: int = K_RRF, limite: int | None = None) -> list[tuple[Hashable, float]]:
    """Fusionne des listes classées (meilleur en premier) ; égalités départagées par l'ordre de première apparition."""
    if k < 0:
        raise ValueError("k doit être positif ou nul")
    scores: dict[Hashable, float] = {}
    for liste in listes:
        vus = set()
        for rang, element in enumerate(liste, start=1):
            if element in vus:  # un doublon dans une même liste ne compte qu'une fois
                continue
            vus.add(element)
            scores[element] = scores.get(element, 0.0) + 1.0 / (k + rang)
    fusion = sorted(scores.items(), key=lambda x: -x[1])  # tri stable : l'ordre d'insertion départage
    return fusion[:limite] if limite is not None else fusion
