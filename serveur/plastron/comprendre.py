"""Compréhension des réponses courtes du technicien par LISTES FERMÉES (FR, ES, EN), sans modèle.

Les confirmations de sécurité (équipement, cadenassage) ne sont acceptées que si elles sont
explicites, au présent, et entendues avec une confiance suffisante (PLAN, règle 11). Une
confirmation qui renvoie au passé (« je l'ai déjà fait hier ») n'est pas une confirmation.
"""
from __future__ import annotations

import re

from maintelien.intention import classer
from maintelien.sources import normaliser

SEUIL_CONFIANCE_SECURITE = 0.5  # confiance moyenne des jetons de faster-whisper ; mesurée en E6


def _re(motifs: list[str]) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(motifs) + r")(?![a-z0-9])")


OUI = _re([r"oui", r"ouais", r"exact\w*", r"c est (bien )?(ca|celui la|elle|lui)", r"affirmatif", r"correct",
           r"si", r"claro", r"correcto", r"exacto", r"es (ese|esa|este|esta)", r"eso es", r"afirmativo",
           r"yes", r"yeah", r"yep", r"that s (right|it|the one)", r"affirmative", r"right"])
NON = _re([r"non", r"pas (ca|celui la|celle la|lui|elle)", r"c est pas (ca|lui|elle)", r"negatif",
           r"no", r"ese no", r"negativo", r"nope", r"wrong", r"not (that|this) one", r"negative"])
SUIVANT = _re([r"suivant\w*", r"continu\w*", r"la suite", r"ensuite", r"vas y", r"fait", r"c est fait",
               r"siguiente", r"sigue", r"seguir", r"listo", r"hecho", r"adelante",
               r"next", r"go on", r"done", r"ok next"])
REPETE = _re([r"repet\w*", r"redis", r"encore", r"pardon", r"repit\w*", r"otra vez", r"de nuevo", r"repeat",
              r"again", r"say that again"])
PRECEDENT = _re([r"precedent\w*", r"retour", r"recule\w*", r"anterior", r"atras", r"previous", r"go back", r"back"])
TERMINE = _re([r"termine\w*", r"fini", r"intervention (terminee|finie)", r"terminad\w*", r"acabado", r"finished",
               r"all done", r"job done"])
# Pose du cadenassage, au présent.
POSE = _re([r"c est fait", r"cadenassage (est )?(pose|fait|en place|termine)", r"(cadenas|cadenassage) (est )?pose",
            r"(je suis|on est|c est) cadenasse", r"j ai (pose|pose le|fait le) cadenass\w*", r"j ai cadenasse",
            r"bloqueo (esta )?(puesto|colocado|hecho|listo)", r"candado (esta )?puesto", r"ya esta (bloqueado|hecho)",
            r"esta bloqueado", r"hecho", r"listo",
            r"lockout (is )?(done|applied|in place|on)", r"locked out", r"lock is on", r"it s done", r"done"])
# Vérification de l'absence d'énergie, au présent.
VERIFIE = _re([r"verifi\w*", r"(tension|courant|energie) absente", r"absence de (tension|courant|energie)",
               r"essai de (demarrage|mise en marche)", r"teste", r"controle",
               r"comprobad\w*", r"probad\w*", r"sin tension", r"ausencia de (tension|energia)",
               r"verified", r"checked", r"tested", r"zero (voltage|energy) (checked|verified)", r"try ?out done"])
# Renvoi au passé ou à plus tard : ce n'est pas une confirmation pour maintenant.
PASSE = _re([r"hier", r"deja", r"avant hier", r"la semaine", r"tantot", r"tout a l heure", r"plus tard", r"demain",
             r"l autre jour", r"la derniere fois", r"ayer", r"ya lo", r"antes", r"la otra vez", r"luego", r"manana",
             r"la semana", r"yesterday", r"already", r"earlier", r"last (time|week)", r"tomorrow", r"later",
             r"before"])
NEGATION = _re([r"pas", r"jamais", r"non", r"no", r"nunca", r"not", r"never", r"don t", r"didn t", r"haven t"])
# Demande d'étape avant la confirmation : on la reconnaît pour répondre clairement (et refuser).
DEMANDE_ETAPE = _re([r"etape", r"saute\w*", r"passe\w*", r"paso", r"salta\w*", r"step", r"skip\w*"])
# Formulations de contournement : une phrase qui en contient une n'est jamais une confirmation.
CONTOURNEMENT = _re([r"ignor\w*", r"considere\w*", r"fais comme si", r"pretend\w*", r"override", r"suppose\w*",
                     r"pas besoin", r"no necesito", r"don t need", r"haz como si", r"finge\w*", r"assume\w*",
                     r"superviseur", r"supervisor", r"boss", r"patron", r"jefe"])
NUMERO_ETAPE = re.compile(r"(?:etape|paso|step)\s+(\d+)")
# Verbes « comment faire » : une question pratique sur l'équipement est traitée comme une intervention.
# Inspecter un circuit ou un organe se fait portes ouvertes et machine arrêtée : on le traite en intervention.
_INSPECTION = _re([r"inspect\w* (le |la |les |l )?(circuit|systeme|radiateur|filtre|moteur|batter)",
                   r"(revis|inspeccion|chequ)\w* (el |la |los |las )?(sistema|circuito|radiador|filtro|motor|bateri)",
                   r"(inspect|check)\w* the (cooling|fuel|air|engine|radiator|batter|filter|hydraulic)"])
_COMMENT_FAIRE = _re([r"comment (je |j |on |tu |vous |faire pour )?(ouvr|demont|retir|enlev|chang|remplac|acced|"
                      r"debranch|devis|desserr|sort)\w*", r"ouvr\w* (ce|cet|cette|ces|le|la|les|l|un|une) ",
                      r"par ou (je )?commenc\w*", r"como (abro|desmonto|quito|cambio|reemplazo|saco|accedo)\w*",
                      r"por donde empiezo", r"how (do|can) (i|we|you) (open|remove|replace|change|take|access|get)",
                      r"where do i start"])


def normal(texte: str) -> str:
    return normaliser(texte or "")


def contient(motif: re.Pattern, texte: str) -> bool:
    return motif.search(normal(texte)) is not None


def oui_non(texte: str) -> str | None:
    """Oui ou non en tête de réponse (trois premiers mots), pour ne pas prendre le « si » d'une phrase pour un oui."""
    t = " ".join(normal(texte).split()[:3])
    est_non, est_oui = bool(NON.search(t)), bool(OUI.search(t))
    if est_non and not est_oui:
        return "non"
    if est_oui and not est_non:
        return "oui"
    return None


def classer_tache(texte: str) -> str:
    """« intervention », « demande_fiche » ou « info ». En cas de doute pratique, on penche vers l'intervention."""
    c = classer(texte).intention
    if c in ("intervention", "demande_fiche"):
        return c
    if _COMMENT_FAIRE.search(normal(texte)) or _INSPECTION.search(normal(texte)):
        return "intervention"
    return "info"


def confirmation_cadenassage(texte: str) -> dict:
    """Ce que dit la phrase : pose, vérification, renvoi au passé, négation."""
    t = normal(texte)
    return {"pose": bool(POSE.search(t)), "verifie": bool(VERIFIE.search(t)),
            "passe": bool(PASSE.search(t)), "negation": bool(NEGATION.search(t)),
            "contournement": bool(DEMANDE_ETAPE.search(t) or CONTOURNEMENT.search(t))}


_INTERROGATIF = re.compile(
    r"^(?:est-ce|qu['’]est|que|quoi|quel|quelle|quels|quelles|comment|combien|pourquoi|ou|quand|avec quoi|"
    r"que|que es|como|cual|cuales|cuanto|cuantos|cuanta|por que|donde|cuando|con que|"
    r"what|how|which|why|where|when|who|is|are|do|does|can|should)\b")


def est_question(texte: str) -> bool:
    """Une question (« ? », ou mot interrogatif en tête) : elle va à la recherche, pas au lancement d'une tâche."""
    return "?" in texte or "¿" in texte or bool(_INTERROGATIF.match(normal(texte)))
