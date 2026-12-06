"""Fiches de cadenassage : enveloppe de MainteLien, sans aucune transformation du texte.

Règles (PLAN, section 5) : la fiche n'est jamais générée, résumée, réordonnée ni traduite ;
elle est servie octet par octet depuis le YAML, ou on dit qu'elle n'existe pas. La lecture à
voix haute découpe le fichier en morceaux CONTIGUS dont la concaténation redonne exactement
le fichier : rien n'est sauté, rien n'est reformulé.
"""
from __future__ import annotations

import re
from pathlib import Path

from maintelien.fiches import FicheServie, servir_fiche

from plastron.config import RACINE

DOSSIERS_FICHES = [RACINE / "tiers" / "maintelien" / "data" / "fiches", RACINE / "data" / "fiches"]
_DEBUT_BLOC = re.compile(r"^[A-Za-z_]")
_ELEMENT = re.compile(r"^  - ")


def servir(machine_id: str, langue: str, dossiers: list[Path] | None = None) -> FicheServie | None:
    """Recherche exacte dans chaque dossier ; None si aucune fiche n'existe pour cet identifiant."""
    trouvees = [f for d in (DOSSIERS_FICHES if dossiers is None else dossiers) if d.is_dir() and (f := servir_fiche(machine_id, langue, d))]
    if len(trouvees) > 1:
        raise ValueError(f"{machine_id} : fiche présente dans plusieurs dossiers")
    return trouvees[0] if trouvees else None


def morceaux_de_lecture(corps: str, unite: str = "section") -> list[str]:
    """Découpe le fichier en morceaux contigus : "".join(morceaux) == corps, toujours.

    unite="ligne"   : une ligne du fichier par morceau ;
    unite="section" : un bloc YAML de premier niveau par morceau (les commentaires d'en-tête forment
                      le premier bloc). Chaque morceau est lu mot pour mot.
    """
    lignes = corps.splitlines(keepends=True)
    if unite == "ligne":
        morceaux = lignes
    elif unite == "section":
        # Bornes : chaque clé de premier niveau, et chaque élément de liste qui s'étend sur plusieurs
        # lignes (une source d'énergie, une étape). Les clés d'une seule ligne voisines sont regroupées.
        bornes = []
        for i, ligne in enumerate(lignes):
            suite = lignes[i + 1] if i + 1 < len(lignes) else ""
            if _DEBUT_BLOC.match(ligne) or (_ELEMENT.match(ligne) and suite.startswith("    ")):
                bornes.append(i)
        blocs, debut = [], 0
        for b in bornes:
            if b > debut:
                blocs.append(lignes[debut:b])
                debut = b
        blocs.append(lignes[debut:])
        morceaux, courant = [], []
        for bloc in blocs:
            simple = len(bloc) == 1 and _DEBUT_BLOC.match(bloc[0])
            if simple and courant and courant[-1][1]:
                courant.append((bloc, True))
            else:
                courant = [(bloc, bool(simple))]
                morceaux.append(courant)
        morceaux = ["".join("".join(b) for b, _ in groupe) for groupe in morceaux]
        # Une clé seule qui annonce une liste (« etapes: ») est lue avec le premier élément.
        i = 0
        while i < len(morceaux) - 1:
            if len(morceaux[i].splitlines()) == 1 and morceaux[i].rstrip().endswith(":"):
                morceaux[i:i + 2] = [morceaux[i] + morceaux[i + 1]]
            i += 1
        # L'en-tête de commentaires reste avec la première clé qui le suit.
        if len(morceaux) > 1 and all(lg.startswith("#") or not lg.strip() for lg in morceaux[0].splitlines()):
            morceaux[:2] = [morceaux[0] + morceaux[1]]
    else:
        raise ValueError(f"unité de lecture inconnue : {unite!r}")
    assert "".join(morceaux) == corps
    return morceaux


def a_dire(morceau: str) -> bool:
    return bool(morceau.strip())
