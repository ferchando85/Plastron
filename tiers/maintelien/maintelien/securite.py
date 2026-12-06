"""Garde-fous du cadenassage sur le texte produit par le LLM (PLAN, section 5, règle 7).

Le LLM ne doit jamais rédiger d'étapes de cadenassage. Tout texte généré qui contient
un mot-clé de cadenassage (FR, ES, EN) est remplacé en entier par un renvoi fixe à la
fiche. Le détecteur est volontairement large : un faux positif coûte une réponse
moins utile, un faux négatif peut coûter une vie.
"""

from __future__ import annotations

import re

from maintelien.sources import normaliser

# Motifs appliqués au texte normalisé (minuscules, sans accents, ponctuation → espace).
MOTS_CLES = [
    # Français
    r"cadenas\w*", r"decadenass\w*", r"consignation\w*", r"deconsign\w*",
    r"consign(er|ez|ons) (la |le |les )?(machine|equipement|installation|groupe|pelle)\w*", r"moraillon\w*",
    r"multicadenas", r"isol\w* (les |des |toutes les )?(sources d )?energies?",
    r"isolement (des |de l )?energies?", r"energies? (residuelles?|accumulees?|emmagasinees?)",
    r"etat d energie (nulle|zero)", r"energie (nulle|zero)", r"verrouill\w* (le |la |les )?(sectionneur|disjoncteur|interrupteur)\w*",
    r"etiquet\w* de (danger|cadenassage|consignation)",
    # Espagnol
    r"bloqueo\w*", r"bloque[ae]r?\w* (de )?(la |las )?(energia|fuentes?)\w*", r"candad\w*",
    r"etiquetad\w*", r"tarjet\w* de (peligro|bloqueo|seguridad)", r"consignacion\w*",
    r"aisl\w* (la |las |de )?(fuentes? de )?energias?", r"energias? (residual|residuales|almacenada|acumulada)s?",
    r"energia cero", r"pinza multicandado",
    # Anglais
    r"lock ?out\w*", r"lock(ed|ing)? out", r"tag ?out\w*", r"tagged out", r"loto",
    r"padlock\w*", r"lock ?box", r"hasp\w*", r"danger tag\w*",
    r"energy (isolation|isolating|control procedure)\w*", r"isolat\w* (all )?(the )?energy",
    r"(stored|residual) energy", r"zero energy( state)?",
    r"1910 147",
]
_MOTIF = re.compile(r"(?<![a-z0-9])(?:" + "|".join(MOTS_CLES) + r")(?![a-z0-9])")

RENVOI_FICHE = {
    "fr": (
        "Le texte généré contenait des consignes de cadenassage et a été retiré. "
        "MainteLien ne rédige jamais d'étapes de cadenassage : suivre uniquement la fiche "
        "de cadenassage de la machine, servie telle quelle, ou la procédure de l'employeur."
    ),
    "es": (
        "El texto generado contenía instrucciones de bloqueo (cadenassage) y se retiró. "
        "MainteLien nunca redacta pasos de bloqueo: seguir únicamente la ficha de bloqueo "
        "de la máquina, entregada tal cual, o el procedimiento del empleador."
    ),
    "en": (
        "The generated text contained lockout instructions and was removed. "
        "MainteLien never writes lockout steps: follow only the machine's lockout sheet, "
        "served as written, or the employer's procedure."
    ),
}


def mots_cles_trouves(texte: str) -> list[str]:
    return [m.group(0) for m in _MOTIF.finditer(normaliser(texte or ""))]


def contient_cadenassage(texte: str) -> bool:
    return bool(_MOTIF.search(normaliser(texte or "")))


def filtrer_reponse_llm(texte: str, langue: str) -> tuple[str, bool]:
    """Renvoie (texte, filtre). Si le texte contient du cadenassage, il est remplacé en entier."""
    if contient_cadenassage(texte):
        return RENVOI_FICHE.get(langue, RENVOI_FICHE["fr"]), True
    return texte, False
