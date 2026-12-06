"""Chargement des embeddings bge-m3 calculés sur Kaggle (data/raw/kaggle/, hors git).

Le Mac ne calcule aucun embedding : il lit les .npy produits par
scripts/kaggle_calcul.py et vérifie leurs empreintes SHA-256 contre le manifeste.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from maintelien.sources import sha256_fichier

MODELE = "BAAI/bge-m3"
DIMENSION = 1024


def verifier_manifeste(dossier: Path, nom: str) -> dict:
    """Lit le manifeste et vérifie l'empreinte de chaque fichier qu'il liste ; lève une erreur au moindre écart."""
    manifeste = json.loads((dossier / nom).read_text(encoding="utf-8"))
    for fichier, attendu in manifeste["fichiers"].items():
        chemin = dossier / fichier
        if not chemin.exists():
            raise FileNotFoundError(f"{fichier} listé dans {nom} mais absent de {dossier}")
        if sha256_fichier(chemin) != attendu:
            raise ValueError(f"empreinte SHA-256 différente pour {fichier}")
    return manifeste


def _matrice(chemin: Path, lignes: int) -> np.ndarray:
    m = np.load(chemin)
    if m.shape != (lignes, DIMENSION):
        raise ValueError(f"{chemin.name} : forme {m.shape}, attendu ({lignes}, {DIMENSION})")
    normes = np.linalg.norm(m, axis=1)
    if not np.allclose(normes, 1.0, atol=1e-3):
        raise ValueError(f"{chemin.name} : vecteurs non normalisés")
    return m.astype(np.float32, copy=False)


def charger_fragments(dossier: Path, strategie: str) -> tuple[list[str], np.ndarray]:
    ids = json.loads((dossier / f"ids_{strategie}.json").read_text(encoding="utf-8"))
    if len(ids) != len(set(ids)):
        raise ValueError(f"identifiants en double dans ids_{strategie}.json")
    return ids, _matrice(dossier / f"emb_{strategie}.npy", len(ids))


def charger_requetes(dossier: Path) -> dict[tuple[int, str], np.ndarray]:
    """Renvoie {(query_id, variante): vecteur} ; variante = « originale » ou « traduite »."""
    import pandas as pd

    meta = pd.read_parquet(dossier / "requetes_encodees.parquet")
    m = _matrice(dossier / "emb_requetes.npy", len(meta))
    cles = list(zip(meta["query_id"].astype(int), meta["variante"]))
    if len(cles) != len(set(cles)):
        raise ValueError("requêtes encodées en double")
    return {cle: m[i] for i, cle in enumerate(cles)}
