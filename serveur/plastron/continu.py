"""Mode continu (PLAN, 6.5) : vérifier sur l'image que l'étape en cours est terminée, puis PROPOSER d'avancer.

- `VerificateurEtape` : question fermée au VLM sur le critère visuel de l'étape (« oui / non / incertain »).
- `SuiviEtape` : il faut N réponses « oui » consécutives (une décision sur plusieurs images, comme le suivi par
  piste de VigieLigne) ; un « non » ou un « incertain » remet le compte à zéro.
- La session ne fait jamais avancer d'elle-même : elle propose, le technicien confirme de vive voix.
  Une étape `securite: true` n'est jamais proposée : seule la voix la fait avancer.
"""
from __future__ import annotations

import base64
import time
from dataclasses import dataclass

QUESTION = {
    "fr": "Regarde l'image. Ce critère est-il rempli : « {critere} » ? Réponds par un seul mot : oui, non ou incertain.",
    "es": "Mira la imagen. ¿Se cumple este criterio: « {critere} »? Responde con una sola palabra: sí, no o incierto.",
    "en": "Look at the image. Is this criterion met: \"{critere}\"? Answer with one word: yes, no or unsure.",
}


def lire_verdict(texte: str) -> str:
    t = texte.strip().lower().lstrip("«\"' ").split()
    mot = t[0].strip(".,!:;") if t else ""
    if mot in ("oui", "yes", "sí", "si"):
        return "oui"
    if mot in ("non", "no"):
        return "non"
    return "incertain"


@dataclass
class Verdict:
    reponse: str      # oui | non | incertain
    brut: str
    duree_s: float


class VerificateurEtape:
    def __init__(self, llm):
        self.llm = llm

    def verifier(self, jpeg: bytes, critere: str, langue: str = "fr") -> Verdict:
        t0 = time.perf_counter()
        # Le critère est rédigé en français dans la procédure : la question reste en français.
        question = QUESTION["fr"].format(critere=critere)
        brut, _ = self.llm.completer([{"role": "user", "content": question}], [base64.b64encode(jpeg).decode()])
        return Verdict(lire_verdict(brut), brut, time.perf_counter() - t0)


class SuiviEtape:
    def __init__(self, n_consecutifs: int = 3):
        self.n = n_consecutifs
        self.etape: int | None = None
        self.compte = 0

    def ajouter(self, etape: int, reponse: str) -> bool:
        """Rend vrai quand l'étape vient d'atteindre N « oui » consécutifs."""
        if etape != self.etape:
            self.etape, self.compte = etape, 0
        self.compte = self.compte + 1 if reponse == "oui" else 0
        return self.compte == self.n

    def remettre(self) -> None:
        self.compte = 0
