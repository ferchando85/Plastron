"""Registre des manuels techniques (data/sources.csv) et vérifications associées.

Les PDF ne sont pas versionnés : ils sont téléchargés puis vérifiés
(empreinte SHA-256 et déclaration de distribution présente en couverture).
"""

from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
from pathlib import Path

COLONNES = [
    "id", "tm", "titre", "equipement", "machine_ids", "url", "hebergeur",
    "declaration_distribution", "date_publication", "date_consultation",
    "pages", "sha256", "statut",
]
STATUTS = {"retenu", "en_attente", "ecarte"}
MARQUEUR_PUBLIC = "approved for public release distribution is unlimited"
MARQUEUR_A = "distribution statement a"


def lire_sources(chemin: Path) -> list[dict[str, str]]:
    with open(chemin, newline="", encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        if lecteur.fieldnames != COLONNES:
            raise ValueError(f"Colonnes inattendues dans {chemin} : {lecteur.fieldnames}")
        return list(lecteur)


def ecrire_sources(chemin: Path, lignes: list[dict[str, str]]) -> None:
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def sha256_fichier(chemin: Path, taille_bloc: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(taille_bloc), b""):
            h.update(bloc)
    return h.hexdigest()


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation remplacée par des espaces."""
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip()


def verifier_declaration(texte_couverture: str, declaration: str) -> dict[str, bool]:
    """Vérifie, dans le texte des premières pages, la déclaration de distribution.

    - ``public`` : la mention « approved for public release; distribution is unlimited » est présente ;
    - ``statement_a`` : l'intitulé « Distribution Statement A » est présent ;
    - ``conforme_csv`` : la déclaration copiée dans sources.csv apparaît telle quelle (après normalisation).
    """
    t = normaliser(texte_couverture)
    return {
        "public": MARQUEUR_PUBLIC in t,
        "statement_a": MARQUEUR_A in t,
        "conforme_csv": normaliser(declaration) in t,
    }
