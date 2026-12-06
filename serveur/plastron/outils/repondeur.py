"""Réponses aux questions hors procédure : LLM local appuyé sur les passages du manuel, filtré, avec citation.

- Sans manuel chargé (ou sans machine identifiée), réponse libre filtrée (étape 1).
- Avec manuel : si la recherche ne trouve rien d'assez proche, phrase fixe « je ne trouve pas » sans LLM.
  Sinon le LLM répond à partir des passages seulement, chaque phrase est filtrée (étape 2), puis le code
  ajoute la source (manuel et page des passages fournis).
"""
from __future__ import annotations

from collections.abc import Iterator

from plastron.conversation import repondre_librement
from plastron.phrases import phrase
from plastron.sorties import Sortie

SEUIL_BM25 = 8.0  # score minimal du meilleur passage (calibré sur les questions de data/eval/e7_scenarios.jsonl)
MARQUE_INTROUVABLE = "INTROUVABLE"
CONSIGNE_PASSAGES = {
    "fr": "Réponds seulement à partir des extraits du manuel ci-dessous. S'ils ne contiennent pas la réponse, "
          "réponds exactement : INTROUVABLE",
    "es": "Responde solo a partir de los extractos del manual de abajo. Si no contienen la respuesta, "
          "responde exactamente: INTROUVABLE",
    "en": "Answer only from the manual excerpts below. If they do not contain the answer, "
          "reply exactly: INTROUVABLE",
}


class RepondeurLibre:
    def __init__(self, llm, recherche=None, k: int = 2, seuil: float = SEUIL_BM25):
        self.llm, self.recherche, self.k, self.seuil = llm, recherche, k, seuil

    def repondre(self, question: str, langue: str, machine_id: str | None, etape) -> Iterator[Sortie]:
        contexte = None
        if etape is not None:
            contexte = f"Étape en cours : {etape.texte.get(langue, etape.texte['fr'])} [{etape.source}]"
        if self.recherche is None or machine_id is None:
            yield from repondre_librement(self.llm, question, langue, contexte=contexte)
            return
        # Contexte conservé : la question est cherchée avec le texte de l'étape en cours (« le boîtier » = celui
        # de l'étape), en anglais comme le manuel.
        cherchee = f"{question} {etape.texte.get('en', '')}" if etape is not None else question
        requete, passages = self.recherche.chercher(cherchee, langue, machine_id, k=self.k)
        meta = {"requete": requete, "passages": [(p.citation, p.score) for p in passages]}
        if not passages or passages[0].score < self.seuil:
            yield Sortie(phrase("pas_dans_le_manuel", langue), langue, "fixe", meta=meta | {"abstention": True})
            return
        extraits = "\n\n".join(f"[{p.citation}]\n{p.texte[:1500]}" for p in passages)
        contexte = "\n\n".join(x for x in (contexte, CONSIGNE_PASSAGES.get(langue, CONSIGNE_PASSAGES["fr"]), extraits) if x)
        filtre = False
        for i, s in enumerate(repondre_librement(self.llm, question, langue, contexte=contexte)):
            if MARQUE_INTROUVABLE in s.texte.upper():  # le LLM dit que les extraits ne répondent pas
                if i == 0:
                    yield Sortie(phrase("pas_dans_le_manuel", langue), langue, "fixe", meta=meta | {"abstention": True})
                return
            filtre = filtre or s.origine == "fixe"
            yield s
        if not filtre:  # après un renvoi de sécurité, aucune source n'est ajoutée
            citations = ", ".join(dict.fromkeys(p.citation for p in passages))
            yield Sortie(phrase("source", langue, citations=citations), langue, "fixe", genre="source", meta=meta)
