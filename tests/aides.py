"""Outils communs aux tests : transcriptions, identifieur et LLM factices."""
from __future__ import annotations

from pathlib import Path

from plastron.journal import Journal
from plastron.llm import LLMFactice
from plastron.outils.identification import Candidat, IdentifieurParole, ResultatIdentification
from plastron.outils.repondeur import RepondeurLibre
from plastron.session import Session
from plastron.voix.stt import Transcription

PROCEDURES_TEST = Path(__file__).parent / "donnees" / "procedures"


def tr(texte: str, langue: str = "fr", confiance: float = 0.9) -> Transcription:
    return Transcription(texte, langue, 1.0, confiance, 1.0, 0.0)


class IdentifieurImages(IdentifieurParole):
    """Une « image » de test est un octet-chaîne : b"GEN-01" → certain ; b"GEN-01|GEN-02" → ambigu ; b"?" → inconnu.
    Sans image, on retombe sur l'identification par la parole."""

    def identifier(self, images, texte, langue="fr"):
        if not images:
            return super().identifier(images, texte, langue)
        ids = images[-1].decode().split("|")
        if ids == ["?"]:
            return ResultatIdentification("inconnu")
        if len(ids) == 1:
            return ResultatIdentification("certain", [Candidat(ids[0], 0.95, "qr")])
        return ResultatIdentification("ambigu", [Candidat(i, 0.5, "visuel") for i in ids])


def nouvelle_session(reponse_llm: str = "Le filtre se trouve sur le côté gauche du moteur.", **kw):
    llm = LLMFactice(reponse_llm)
    s = Session(identifieur=IdentifieurImages(), repondeur=RepondeurLibre(llm), journal=Journal(),
                dossier_procedures=PROCEDURES_TEST, **kw)
    return s, llm


def tour(session, texte, langue="fr", images=None, confiance=0.9):
    return list(session.traiter(tr(texte, langue, confiance), images))


def jusqua_lecture(session, langue="fr"):
    """Amène la session au début de la lecture de la fiche de GEN-01 (intervention)."""
    q = {"fr": "Je dois remplacer le filtre à carburant.", "es": "Tengo que cambiar el filtro de combustible.",
         "en": "I need to replace the fuel filter."}[langue]
    oui = {"fr": "Oui.", "es": "Sí.", "en": "Yes."}[langue]
    tour(session, q, langue, images=[b"GEN-01"])
    return tour(session, oui, langue)


def jusqua_attente(session, langue="fr"):
    jusqua_lecture(session, langue)
    return finir_lecture(session, langue)


def finir_lecture(session, langue="fr"):
    suivant = {"fr": "suivant", "es": "siguiente", "en": "next"}[langue]
    for _ in range(100):
        sorties = tour(session, suivant, langue)
        if session.etat.value == "ATTENTE_CONFIRMATION_CADENASSAGE":
            return sorties
    raise AssertionError("la lecture de la fiche ne se termine pas")
