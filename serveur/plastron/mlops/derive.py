"""Suivi de dérive de l'identification, à partir du journal de session (SQLite, texte seulement).

Signal : la répartition des statuts d'identification (certain, ambigu, inconnu) et le taux de « je ne reconnais
pas ». Comparaison avec une période de référence par l'indice de stabilité de population (PSI) ; alerte au-delà
d'un seuil (0,2 par défaut ; usage courant : 0,1 = changement modéré, 0,25 = changement important).
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

STATUTS = ("certain", "ambigu", "inconnu")
SEUIL_PSI = 0.2


def lire_identifications(chemin: Path | str) -> list[dict]:
    con = sqlite3.connect(str(chemin))
    try:
        lignes = con.execute("SELECT session, details FROM evenements WHERE genre = 'identification'").fetchall()
    finally:
        con.close()
    return [{"session": s, **json.loads(d)} for s, d in lignes]


def repartition(evenements: list[dict]) -> dict[str, float]:
    n = len(evenements)
    if n == 0:
        raise ValueError("aucune identification dans le journal")
    return {s: sum(e["statut"] == s for e in evenements) / n for s in STATUTS}


def psi(reference: dict[str, float], courant: dict[str, float], eps: float = 1e-4) -> float:
    total = 0.0
    for k in STATUTS:
        r, c = max(reference.get(k, 0.0), eps), max(courant.get(k, 0.0), eps)
        total += (c - r) * math.log(c / r)
    return total


def comparer(reference: list[dict], courant: list[dict], seuil: float = SEUIL_PSI) -> dict:
    rr, rc = repartition(reference), repartition(courant)
    valeur = psi(rr, rc)
    return {"n_reference": len(reference), "n_courant": len(courant), "repartition_reference": rr,
            "repartition_courante": rc, "psi": round(valeur, 4), "seuil": seuil, "alerte": valeur > seuil,
            "non_reconnu_reference": round(rr["inconnu"], 4), "non_reconnu_courant": round(rc["inconnu"], 4)}
