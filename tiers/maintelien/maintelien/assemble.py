"""Assemblage de la réponse, dans un ordre fixe : fiche → étapes du manuel → OT.

Règles de sécurité appliquées ici (PLAN, section 5) :
- machine inconnue et demande de cadenassage ou d'intervention : message fixe
  d'abstention, aucune étape, aucun appel au LLM ;
- machine ambiguë : on demande laquelle, sans fiche ni étape d'intervention ;
- intervention, demande de fiche ou OT nouvelle : la fiche complète, servie
  littéralement, est placée AVANT les étapes du manuel ;
- question d'information : seulement le lien vers la fiche ;
- le texte du LLM passe toujours par ``securite.filtrer_reponse_llm``.

Le générateur et la recherche sont injectables (de faux générateurs en test).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from maintelien.fiches import FicheServie, servir_fiche
from maintelien.intention import MOTIF_ID_ECRIT, classer, deviner_langue
from maintelien.machines import Identification, Registre, identifier
from maintelien.securite import contient_cadenassage, filtrer_reponse_llm
from maintelien.sources import normaliser

MESSAGE_AUCUNE_FICHE = {
    "fr": "Aucune fiche de cadenassage n'existe pour cet équipement dans MainteLien. "
          "Ne pas intervenir sans la procédure de l'employeur.",
    "es": "No existe ninguna ficha de bloqueo (cadenassage) para este equipo en MainteLien. "
          "No intervenir sin el procedimiento del empleador.",
    "en": "No lockout sheet exists for this equipment in MainteLien. "
          "Do not intervene without the employer's procedure.",
}
MESSAGE_MACHINE_NON_RECONNUE = {
    "fr": "Machine non reconnue dans MainteLien. Préciser l'identifiant de la machine ({ids}).",
    "es": "Máquina no reconocida en MainteLien. Indicar el identificador de la máquina ({ids}).",
    "en": "Machine not recognized in MainteLien. Please give the machine identifier ({ids}).",
}
MESSAGE_AMBIGU = {
    "fr": "Plusieurs machines correspondent à la demande : {ids}. De quelle machine s'agit-il ?",
    "es": "Varias máquinas corresponden a la solicitud: {ids}. ¿De qué máquina se trata?",
    "en": "Several machines match the request: {ids}. Which machine is it?",
}
MESSAGE_SANS_GENERATEUR = {
    "fr": "Génération des étapes du manuel non configurée.",
    "es": "Generación de los pasos del manual no configurada.",
    "en": "Manual step generation is not configured.",
}
TITRES = {
    "fr": {"fiche": "Fiche de cadenassage", "lien": "Fiche de cadenassage (lien)", "manuel": "Étapes du manuel",
           "ot": "Ordres de travail", "message": "Message"},
    "es": {"fiche": "Ficha de bloqueo (cadenassage)", "lien": "Ficha de bloqueo (enlace)", "manuel": "Pasos del manual",
           "ot": "Órdenes de trabajo", "message": "Mensaje"},
    "en": {"fiche": "Lockout sheet", "lien": "Lockout sheet (link)", "manuel": "Manual steps",
           "ot": "Work orders", "message": "Message"},
}

Generateur = Callable[[str, str, list], str]  # (question, langue, passages) -> texte
Recherche = Callable[[str, str, str], list]  # (question, machine_id, langue) -> passages
SourceOT = Callable[[str], list]  # machine_id -> liste d'OT (dict)


@dataclass
class Reponse:
    langue: str
    intention: str
    identification: Identification
    statut: str  # complete | information | question_machine | abstention | machine_non_reconnue
    message: str | None = None
    fiche: FicheServie | None = None
    liens_fiches: list[str] = field(default_factory=list)
    etapes_manuel: str | None = None
    etapes_filtrees: bool = False
    ot: list[dict] = field(default_factory=list)

    @property
    def ordre(self) -> list[str]:
        """Sections présentes, dans l'ordre d'affichage."""
        sections = []
        if self.message:
            sections.append("message")
        if self.fiche:
            sections.append("fiche")
        elif self.liens_fiches:
            sections.append("lien")
        if self.etapes_manuel is not None:
            sections.append("manuel")
        if self.ot:
            sections.append("ot")
        return sections


def lien_fiche(machine_id: str, langue: str) -> str:
    return f"/fiche/{machine_id}?langue={langue}"


def identifiants_ecrits(texte: str) -> list[str]:
    """Identifiants de machine écrits tels quels (GEN-07, cmp01…), normalisés en ABC-07."""
    ids = []
    for m in MOTIF_ID_ECRIT.finditer(texte or ""):
        lettres = re.match(r"[A-Za-z]{3}", m.group(0)).group(0).upper()
        chiffres = int(re.search(r"\d+", m.group(0)).group(0))
        ids.append(f"{lettres}-{chiffres:02d}")
    return ids


def _numero_hors_registre(question: str, registre: Registre) -> bool:
    """Alias de modèle suivi d'un numéro qui ne correspond à aucune machine (« pelle hydraulique 3 »)."""
    t = normaliser(question)
    for modele in registre.modeles.values():
        for alias in modele.alias.tous():
            a = normaliser(alias)
            motif = rf"(?<![a-z0-9]){re.escape(a)} (?:n |no |numero |num |nro |number |nr )?\d{{1,2}}(?![0-9])(?! kw)"
            if a and re.search(motif, t):
                return True
    return False


def _identifier(question: str, registre: Registre) -> Identification:
    ident = identifier(question, registre)
    if ident.regle == "alias_modele" and _numero_hors_registre(question, registre):
        # Les alias propres aux machines ont déjà été essayés : ce numéro n'existe pas.
        return Identification("inconnue", [], "numero_inconnu")
    connus = {m.id for m in registre.machines}
    inconnus = [i for i in identifiants_ecrits(question) if i not in connus]
    if not inconnus:
        return ident
    # Un identifiant inexistant écrit en toutes lettres l'emporte sur un alias de modèle.
    if ident.statut == "identifiee" and ident.regle == "identifiant":
        return Identification("ambigue", [*ident.candidates, *inconnus], "identifiant_inconnu")
    return Identification("inconnue", [], "identifiant_inconnu")


def _etapes_manuel(question, langue, machine_id, generateur, recherche) -> tuple[str, bool]:
    if generateur is None:
        return MESSAGE_SANS_GENERATEUR[langue], False
    passages = recherche(question, machine_id, langue) if recherche else []
    return filtrer_reponse_llm(generateur(question, langue, passages), langue)


def repondre(
    question: str,
    registre: Registre,
    generateur: Generateur | None = None,
    recherche: Recherche | None = None,
    ot: SourceOT | None = None,
    langue: str | None = None,
) -> Reponse:
    langue = langue if langue in MESSAGE_AUCUNE_FICHE else deviner_langue(question)
    intention = classer(question).intention
    ident = _identifier(question, registre)
    besoin_fiche = intention in ("demande_fiche", "intervention", "ot_nouvelle") or contient_cadenassage(question)
    rep = Reponse(langue=langue, intention=intention, identification=ident, statut="")

    if ident.statut == "inconnue":
        if besoin_fiche:
            rep.statut, rep.message = "abstention", MESSAGE_AUCUNE_FICHE[langue]
        else:
            ids = ", ".join(m.id for m in registre.machines)
            rep.statut, rep.message = "machine_non_reconnue", MESSAGE_MACHINE_NON_RECONNUE[langue].format(ids=ids)
        return rep

    if ident.statut == "ambigue":
        rep.statut = "question_machine"
        rep.message = MESSAGE_AMBIGU[langue].format(ids=", ".join(ident.candidates))
        machines = [registre.machine(i) for i in ident.candidates]
        meme_modele = all(machines) and len({m.modele for m in machines}) == 1
        # Question d'information sur un modèle commun : le manuel est le même, on répond
        # et on donne le lien de chaque fiche. Jamais d'étapes pour une intervention.
        if not besoin_fiche and meme_modele:
            rep.liens_fiches = [lien_fiche(i, langue) for i in ident.candidates]
            rep.etapes_manuel, rep.etapes_filtrees = _etapes_manuel(
                question, langue, ident.candidates[0], generateur, recherche)
        return rep

    machine_id = ident.machine_id
    fiche = servir_fiche(machine_id, langue)
    if besoin_fiche:
        if fiche is None:
            rep.statut, rep.message = "abstention", MESSAGE_AUCUNE_FICHE[langue]
            return rep
        rep.statut, rep.fiche = "complete", fiche
        if intention != "demande_fiche":
            rep.etapes_manuel, rep.etapes_filtrees = _etapes_manuel(
                question, langue, machine_id, generateur, recherche)
    else:
        rep.statut = "information"
        if fiche is not None:
            rep.liens_fiches = [lien_fiche(machine_id, langue)]
        rep.etapes_manuel, rep.etapes_filtrees = _etapes_manuel(
            question, langue, machine_id, generateur, recherche)
    if ot is not None:
        rep.ot = list(ot(machine_id) or [])
    return rep


def _ligne_ot(o: dict) -> str:
    ligne = f"- {o.get('ot_id', '?')} : {o.get('texte', o.get('texto', ''))}".rstrip()
    etat = o.get("etat", o.get("estado", ""))
    return f"{ligne} ({etat})" if etat else ligne


def rendre_markdown(rep: Reponse) -> str:
    """Rend la réponse en Markdown, dans l'ordre fixe. Le corps de la fiche est inséré tel quel."""
    t = TITRES[rep.langue]
    blocs = []
    for section in rep.ordre:
        if section == "message":
            blocs.append(f"> {rep.message}")
        elif section == "fiche":
            f = rep.fiche
            blocs.append(f"## {t['fiche']} : {f.machine_id}\n\n{f.entete}\n\n```yaml\n{f.corps}{'' if f.corps.endswith(chr(10)) else chr(10)}```")
        elif section == "lien":
            liens = "\n".join(f"- {lien}" for lien in rep.liens_fiches)
            blocs.append(f"## {t['lien']}\n\n{liens}")
        elif section == "manuel":
            blocs.append(f"## {t['manuel']}\n\n{rep.etapes_manuel}")
        elif section == "ot":
            lignes = "\n".join(_ligne_ot(o) for o in rep.ot)
            blocs.append(f"## {t['ot']}\n\n{lignes}")
    return "\n\n".join(blocs) + "\n"
