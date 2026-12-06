"""Classement de l'intention par règles (FR, ES, EN), sans modèle statistique.

Quatre intentions (PLAN, section 6) :
- ``demande_fiche`` : la question porte sur le cadenassage lui-même ;
- ``intervention`` : la question implique d'intervenir sur la machine (règle 4 :
  changer, remplacer, démonter, nettoyer, ajuster, réparer, inspecter à l'intérieur…) ;
- ``ot_nouvelle`` : texte court d'atelier avec un identifiant de machine (« GEN-02 démarre pas ») ;
- ``info_manuel`` : tout le reste (question de fonctionnement ou de diagnostic).

Priorité : demande_fiche > intervention > ot_nouvelle > info_manuel. En cas de doute,
la règle penche vers l'intervention, car elle entraîne l'affichage de la fiche complète.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from maintelien.securite import contient_cadenassage
from maintelien.sources import normaliser

INTENTIONS = ("info_manuel", "intervention", "demande_fiche", "ot_nouvelle")

# Demandes explicites de fiche ou de procédure de sécurité, en plus des mots-clés de cadenassage.
_DEMANDE_FICHE = [
    r"fiche (de )?(securite|cadenassage|consignation)", r"procedure de (securite|cadenassage|consignation)",
    r"ficha de (bloqueo|seguridad|consignacion)", r"procedimiento de (bloqueo|seguridad|consignacion)",
    r"lock ?out (sheet|procedure)", r"safety (sheet|procedure)", r"energy control",
]

# Verbes d'intervention, avec conjugaisons et fautes courantes. Appliqués au texte normalisé.
_INTERVENTION = [
    # Français
    r"chang(e|er|es|ez|eons|e|ement|ements)", r"chnag\w*", r"remplac\w*", r"remplass\w*",
    r"demont\w*", r"desassembl\w*", r"nettoy\w*", r"netoy\w*", r"ajust\w*", r"regl(er|ez|e|age)",
    r"repar\w*", r"reparr\w*", r"depann\w*", r"inspect\w* (a l |l )?(interieur|dedans)",
    r"ouvr(ir|e|ez) (le |la |les |l )?(capot|carter|panneau|porte|couvercle|boitier|circuit|radiateur|reservoir)\w*",
    r"vidang\w*", r"purg\w*", r"grais\w*", r"lubrifi\w*", r"resserr\w*", r"serr(er|ez) ", r"desserr\w*",
    r"debranch\w*", r"rebranch\w*", r"soud\w*", r"debouch\w*", r"intervenir", r"intervention",
    r"travaill\w* (sur|dans|sous)", r"mettre (la |le )?main", r"faire l entretien", r"entretenir",
    r"remettre en etat", r"retir(er|ez|e) (le |la |les |l )", r"enlev\w*", r"poser (un |une |le |la |les )",
    r"install(er|ez) (un |une |le |la |les )",
    # Espagnol
    r"cambi(ar|o|e|amos|ando|en|ado)", r"camiar", r"cambair", r"reemplaz\w*", r"remplaz\w*", r"sustitu\w*",
    r"desmont\w*", r"desarm\w*", r"limpi\w*", r"ajust\w*", r"arregl\w*", r"repar\w*",
    r"inspeccion\w* (por )?dentro", r"revis\w* (por )?dentro", r"abr(ir|o|a) (el |la |los |las )",
    r"engras\w*", r"apret\w*", r"afloj\w*", r"desconect\w*", r"purgar", r"drenar", r"vaciar",
    r"dar mantenimiento", r"hacer (el )?mantenimiento", r"meter (la )?mano", r"trabaj\w* (en|sobre|debajo)",
    r"quit(ar|o|e) (el |la |los |las )", r"sacar (el |la |los |las )", r"instal(ar|o) (el |la |un |una )",
    # Anglais
    r"chang(e|es|ed|ing)", r"replac\w*", r"repalc\w*", r"replase\w*", r"swap\w*", r"remov(e|es|ed|ing)",
    r"dismantl\w*", r"disassembl\w*", r"take (it )?apart", r"clean\w*", r"cleen\w*", r"adjust\w*",
    r"repair\w*", r"fix(es|ed|ing)?", r"inspect\w* inside", r"look inside", r"open(ing)? (up )?the",
    r"tighten\w*", r"loosen\w*", r"drain\w*", r"bleed\w*", r"greas\w*", r"weld\w*", r"disconnect\w*",
    r"servic(e|ing) (the|it|its|my|this|that)", r"work(ing)? (on|in|under)", r"overhaul\w*", r"install\w*",
]

# Indices d'un texte d'atelier (symptôme bref) plutôt que d'une question.
_ATELIER = [
    r"demarre pas", r"part pas", r"marche pas", r"fonctionne pas", r"fuite\w*", r"bruit\w*", r"odeur\w*",
    r"vibr\w*", r"chauff\w*", r"surchauff\w*", r"alarme\w*", r"panne\w*", r"hs", r"ok", r"batt",
    r"no arranca", r"no prende", r"fuga\w*", r"ruido\w*", r"olor\w*", r"calienta\w*", r"falla\w*",
    r"won ?t start", r"no start", r"leak\w*", r"nois\w*", r"smell\w*", r"overheat\w*", r"alarm\w*",
    r"fault\w*", r"dead", r"low", r"bas", r"baja",
]
# Identifiant de machine tel qu'écrit en atelier : GEN-02, gen02, GEN 2, exc-1.
MOTIF_ID_ECRIT = re.compile(r"(?<![A-Za-z0-9])(?:[A-Za-z]{3}-\s?\d{1,2}|[A-Za-z]{3}0\d|[A-Z]{3} \d{1,2})(?![0-9])(?!\s?[kK][wW])")


def _compile(motifs: list[str]) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(motifs) + r")(?![a-z0-9])")


_RE_FICHE = _compile(_DEMANDE_FICHE)
_RE_INTERVENTION = _compile(_INTERVENTION)
_RE_ATELIER = _compile(_ATELIER)


@dataclass
class Classement:
    intention: str
    indices: list[str] = field(default_factory=list)


def classer(texte: str) -> Classement:
    t = normaliser(texte or "")
    if contient_cadenassage(texte) or _RE_FICHE.search(t):
        trouves = [m.group(0) for m in _RE_FICHE.finditer(t)] or ["cadenassage"]
        return Classement("demande_fiche", trouves)
    verbes = [m.group(0) for m in _RE_INTERVENTION.finditer(t)]
    if verbes:
        return Classement("intervention", verbes)
    mots = t.split()
    est_question = "?" in (texte or "") or "¿" in (texte or "")
    if MOTIF_ID_ECRIT.search(texte or "") and len(mots) <= 15 and not est_question:
        if _RE_ATELIER.search(t) or "," in (texte or ""):
            return Classement("ot_nouvelle", [m.group(0) for m in _RE_ATELIER.finditer(t)])
    return Classement("info_manuel")


def classer_intention(texte: str) -> str:
    return classer(texte).intention


# Détection de langue minimale, en attendant le module langue (jour 4) : mots outils.
_MOTS_LANGUE = {
    "fr": {"le", "la", "les", "du", "des", "de", "je", "dois", "pour", "est", "avec", "sur", "une", "un",
           "quoi", "quel", "quelle", "comment", "faut", "il", "pas", "ne", "et", "au", "aux", "ce", "cette",
           "groupe", "pelle", "generatrice", "fiche", "remplacer", "changer", "qu", "j", "l", "d"},
    "es": {"el", "la", "los", "las", "del", "de", "que", "para", "con", "como", "cual", "es", "una", "un",
           "por", "en", "hay", "debo", "tengo", "y", "al", "se", "este", "esta", "generador", "excavadora",
           "ficha", "cambiar", "no", "lo", "mi"},
    "en": {"the", "of", "to", "for", "with", "how", "what", "which", "is", "a", "an", "i", "need", "do",
           "on", "in", "and", "my", "it", "this", "that", "generator", "excavator", "sheet", "replace",
           "change", "should", "can", "does"},
}


def deviner_langue(texte: str, defaut: str = "fr") -> str:
    """Délègue au module de langue (lingua, avec repli pour les textes courts)."""
    from maintelien.langue import detecter_langue

    return detecter_langue(texte or "", defaut=defaut)
