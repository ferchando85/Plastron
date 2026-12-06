"""Mesures de recherche au niveau de la page : nDCG@k (gradué), Recall@k, MRR."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence


def pages_classees(fragments_classes: Iterable[Sequence[int]]) -> list[int]:
    """Transforme une liste classée de fragments (chacun couvre des pages) en pages classées, sans doublon."""
    vues: dict[int, None] = {}
    for pages in fragments_classes:
        for p in pages:
            vues.setdefault(p)
    return list(vues)


def ndcg_a_k(classement: Sequence[int], pertinence: dict[int, int], k: int = 10) -> float:
    dcg = sum((2 ** pertinence.get(p, 0) - 1) / math.log2(i + 2) for i, p in enumerate(classement[:k]))
    ideal = sorted(pertinence.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else 0.0


def rappel_a_k(classement: Sequence[int], pertinence: dict[int, int], k: int = 5) -> float:
    pertinentes = {p for p, g in pertinence.items() if g > 0}
    if not pertinentes:
        return 0.0
    return len(pertinentes & set(classement[:k])) / len(pertinentes)


def mrr(classement: Sequence[int], pertinence: dict[int, int]) -> float:
    for i, p in enumerate(classement):
        if pertinence.get(p, 0) > 0:
            return 1.0 / (i + 1)
    return 0.0


def centile(valeurs: Sequence[float], q: float) -> float:
    """Centile q (0-100) par interpolation linéaire, comme numpy.percentile par défaut."""
    if not valeurs:
        return float("nan")
    v = sorted(valeurs)
    pos = (len(v) - 1) * q / 100
    bas = math.floor(pos)
    haut = min(bas + 1, len(v) - 1)
    return v[bas] + (v[haut] - v[bas]) * (pos - bas)


def accord(a: Sequence, b: Sequence) -> dict:
    """Accord entre deux juges sur les mêmes cas : pourcentage d'accord et kappa de Cohen."""
    if len(a) != len(b):
        raise ValueError("les deux listes de jugements n'ont pas la même longueur")
    n = len(a)
    if n == 0:
        return {"n": 0, "accord": float("nan"), "kappa": float("nan")}
    po = sum(x == y for x, y in zip(a, b)) / n
    categories = set(a) | set(b)
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in categories)
    if pe == 1:
        kappa = 1.0 if po == 1 else 0.0  # un seul libellé partout : kappa non défini, on le borne
    else:
        kappa = (po - pe) / (1 - pe)
    return {"n": n, "accord": po, "kappa": kappa}
