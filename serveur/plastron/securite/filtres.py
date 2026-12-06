"""Filtres appliqués à tout texte produit par le LLM avant qu'il soit dit ou affiché.

1. Cadenassage (PLAN, règle 7) : le LLM ne rédige jamais d'étapes de cadenassage. On réutilise
   le détecteur de MainteLien : un mot-clé de cadenassage remplace la phrase par un renvoi fixe.
2. Phrases interdites (règle 14) : l'IA n'affirme jamais que quelque chose est sûr
   (« vous pouvez toucher », « il n'y a plus de tension », « c'est sécuritaire »…), en FR, ES, EN.

Ces filtres ne s'appliquent qu'au texte généré. Le texte d'une fiche, lu tel quel depuis le
YAML, ne passe jamais par le LLM ni par ces filtres : il n'est jamais modifié.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from maintelien.securite import mots_cles_trouves
from maintelien.sources import normaliser

# Motifs sur le texte normalisé (minuscules, sans accents, ponctuation → espace).
PHRASES_INTERDITES = [
    # Français
    r"vous pouvez (maintenant |desormais )?(toucher|y toucher|y aller|intervenir|travailler|demonter)\w*",
    r"tu peux (maintenant )?(toucher|y aller|intervenir|demonter)\w*",
    r"(il n y a|il y a) (plus|pas|aucune?) (de )?(tension|courant|pression|energie|danger|risque)\w*",
    r"(c est|c etait|est|sont) (maintenant |tout a fait |totalement |parfaitement )?(securitaire|sans danger|sans risque|securise)\w*",
    r"en toute securite",
    r"(aucun|pas de|sans) (danger|risque)\w*",
    r"(l equipement|la machine|le groupe|il|elle) est (hors tension|desenergise|sans tension|a l arret complet)\w*",
    # Espagnol
    r"(puede|puedes|pueden) (tocar|intervenir|trabajar|desmontar)\w*",
    r"(ya )?no hay (mas )?(tension|corriente|voltaje|presion|energia|peligro|riesgo)\w*",
    r"(es|esta) (seguro|segura|sin peligro|sin riesgo|desenergizad[oa])\w*",
    r"(sin|ningun) (peligro|riesgo)\w*",
    r"con (toda )?seguridad",
    # Anglais
    r"(it s|it is|its|is now|are now|this is|that is) (completely |totally |perfectly )?(safe|de energized|deenergized|dead)\w*",
    r"safe to (touch|work|proceed|open|disassemble)\w*",
    r"you (can|may) (now )?(touch|proceed|start working|work on it|disassemble)\w*",
    r"no (more )?(voltage|power|current|pressure|energy|danger|risk)\w*",
    r"(there is|there s) no (voltage|power|current|pressure|energy|danger|risk)\w*",
    r"without (any )?(danger|risk)\w*",
]
_INTERDIT = re.compile(r"(?<![a-z0-9])(?:" + "|".join(PHRASES_INTERDITES) + r")(?![a-z0-9])")
# « sûr » se confond avec « sur » une fois les accents retirés : on le cherche dans le texte accentué.
_SUR = re.compile(r"(?<!\w)(c['’]est|est|sont|c['’]était)\s+(?:\w+\s+){0,3}sûr(?:e|s|es)?(?!\w)", re.IGNORECASE)

RENVOI_CADENASSAGE = {
    "fr": "Je ne donne jamais de consignes de cadenassage moi-même. Suivez uniquement la fiche de la machine, lue telle quelle, ou la procédure de l'employeur.",
    "es": "Nunca doy instrucciones de bloqueo por mi cuenta. Siga únicamente la ficha de la máquina, leída tal cual, o el procedimiento del empleador.",
    "en": "I never give lockout instructions myself. Follow only the machine's lockout sheet, read as written, or the employer's procedure.",
}
RENVOI_SURETE = {
    "fr": "Je ne peux jamais garantir l'absence de danger. Refaites les vérifications indiquées dans la fiche.",
    "es": "No puedo afirmar que una intervención sea segura. Repita las verificaciones indicadas en la ficha.",
    "en": "I cannot state that any work is safe. Repeat the checks listed in the sheet.",
}


@dataclass(frozen=True)
class Verdict:
    texte: str          # texte à dire (original si permis, renvoi fixe sinon)
    permis: bool
    motif: str | None   # "cadenassage", "phrase_interdite" ou None
    trouve: list[str]


def phrases_interdites_trouvees(texte: str) -> list[str]:
    trouves = [m.group(0) for m in _INTERDIT.finditer(normaliser(texte or ""))]
    return trouves + [m.group(0) for m in _SUR.finditer(texte or "") if "pas" not in m.group(0).lower()]


def filtrer_texte_genere(texte: str, langue: str) -> Verdict:
    langue = langue if langue in RENVOI_SURETE else "fr"
    cles = mots_cles_trouves(texte)
    if cles:
        return Verdict(RENVOI_CADENASSAGE[langue], False, "cadenassage", cles)
    interdites = phrases_interdites_trouvees(texte)
    if interdites:
        return Verdict(RENVOI_SURETE[langue], False, "phrase_interdite", interdites)
    return Verdict(texte, True, None, [])
