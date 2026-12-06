"""Réordonnancement multilingue (bge-reranker-v2-m3).

Les scores sont calculés sur GPU dans Kaggle (scripts/kaggle_calcul.py, phase
« rerank ») pour les 50 premiers candidats de la recherche hybride ; ce module
ne fait que réordonner les candidats à partir de ces scores.
"""

from __future__ import annotations

from collections.abc import Sequence

MODELE = "BAAI/bge-reranker-v2-m3"
NB_CANDIDATS = 50


def reordonner(candidats: Sequence[str], scores: dict[str, float]) -> list[tuple[str, float]]:
    """Trie les candidats par score décroissant ; un candidat sans score est une erreur (jamais ignoré en silence)."""
    manquants = [c for c in candidats if c not in scores]
    if manquants:
        raise KeyError(f"{len(manquants)} candidat(s) sans score de réordonnancement, p. ex. {manquants[0]!r}")
    ordre = sorted(range(len(candidats)), key=lambda i: (-scores[candidats[i]], i))
    return [(candidats[i], scores[candidats[i]]) for i in ordre]
