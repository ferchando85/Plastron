"""Détection de la langue d'un texte : français, espagnol ou anglais seulement.

On s'appuie sur lingua (lingua-language-detector), restreint aux trois langues
du système. Les textes d'atelier sont souvent très courts (« GEN-02 démarre pas »),
alors on retire d'abord ce qui ne porte pas la langue (citations [TM, p.],
identifiants de machine, nombres) et, s'il ne reste presque rien, on se replie
sur des indices simples (¿, ñ, accents, petits mots fréquents), puis sur une
langue par défaut.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

LANGUES = ("fr", "es", "en")
LANGUE_DEFAUT = "fr"  # public visé : ateliers du Québec
MIN_LETTRES = 4  # en dessous, lingua n'est pas fiable : on passe au repli

_CITATION = re.compile(r"\[[^\[\]]*\bp\.\s*[^\]]*\]")
_IDENTIFIANT = re.compile(r"(?<![\w-])[\w-]*\d[\w-]*")  # GEN-02, 2-9, 60, MEP-806A…
_MOT = re.compile(r"[^\W\d_]+", re.UNICODE)

_MOTS_INDICES = {
    "fr": {"le", "la", "les", "des", "du", "est", "et", "pas", "ne", "une", "un", "au", "aux", "quoi", "comment",
           "pourquoi", "quel", "quelle", "où", "je", "il", "sur", "avec", "dans", "faut"},
    "es": {"el", "los", "las", "es", "y", "no", "una", "un", "del", "al", "qué", "que", "cómo", "como", "por",
           "cuál", "dónde", "yo", "con", "en", "hay", "se"},
    "en": {"the", "is", "and", "not", "a", "an", "of", "to", "what", "how", "why", "which", "where", "i", "it",
           "on", "with", "in", "does", "do", "won't", "doesn't"},
}
_CARACTERES_INDICES = {
    "es": set("ñ¿¡áíóú"),
    "fr": set("àâçèêëîïôûùœæ"),
}


@lru_cache(maxsize=1)
def _detecteur():
    from lingua import Language, LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_languages(Language.FRENCH, Language.SPANISH, Language.ENGLISH).build()


def nettoyer(texte: str) -> str:
    """Retire citations, identifiants et nombres, qui ne disent rien de la langue."""
    texte = _CITATION.sub(" ", texte)
    texte = _IDENTIFIANT.sub(" ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def _par_indices(texte: str) -> str | None:
    """Repli pour les textes très courts : caractères propres à une langue, puis petits mots fréquents."""
    minuscule = unicodedata.normalize("NFC", texte.lower())
    scores = {code: sum(c in jeu for c in minuscule) * 2 for code, jeu in _CARACTERES_INDICES.items()}
    scores["en"] = 0
    for mot in _MOT.findall(minuscule):
        for code, mots in _MOTS_INDICES.items():
            if mot in mots:
                scores[code] += 1
    meilleur = max(scores.values())
    gagnants = [c for c in LANGUES if scores[c] == meilleur]
    return gagnants[0] if meilleur > 0 and len(gagnants) == 1 else None


def detecter_langue(texte: str, defaut: str = LANGUE_DEFAUT) -> str:
    """Renvoie « fr », « es » ou « en ». Le texte vide ou sans lettres donne la langue par défaut."""
    if defaut not in LANGUES:
        raise ValueError(f"langue par défaut inconnue : {defaut}")
    propre = nettoyer(texte)
    lettres = sum(c.isalpha() for c in propre)
    if lettres == 0:
        return defaut
    if lettres < MIN_LETTRES:
        return _par_indices(propre) or defaut
    langue = _detecteur().detect_language_of(propre)
    if langue is None:
        return _par_indices(propre) or defaut
    return langue.iso_code_639_1.name.lower()
