"""Recherche dans les manuels techniques, avec citation (PLAN, 6.5 : « RAG avec cita »).

Les manuels sont en anglais : une question en français ou en espagnol est d'abord traduite en anglais
par le LLM (seulement la requête de recherche, jamais une fiche). La recherche est lexicale (BM25,
reprise de MainteLien) et limitée aux manuels du modèle de l'équipement identifié. La citation
(manuel et page) est construite par le code à partir des passages retenus, pas par le LLM.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml
from maintelien.chunking import Fragment
from maintelien.index_bm25 import IndexBM25
from maintelien.sources import normaliser

from plastron.config import RACINE

FICHIER_GLOSSAIRE = RACINE / "data" / "glossaire_manuels.yaml"


def termes_du_glossaire(question: str, fichier: Path = FICHIER_GLOSSAIRE) -> list[str]:
    """Termes des manuels correspondant aux mots d'atelier présents dans la question (règle fixe)."""
    t = f" {normaliser(question)} "
    entrees = yaml.safe_load(fichier.read_text(encoding="utf-8")) or []
    return [e["manuel"] for e in entrees if any(f" {normaliser(m)} " in t for m in e["mots"])]

CONSIGNE_TRADUCTION = ("Rewrite this maintenance technician's question as an English search query for a US Army "
                       "technical manual, in 3 to 8 English words. Answer with the words only.")
_ENTETE = re.compile(r"^(ARMY TM|AIR FORCE TO|MARINE CORPS TM)[^\n]*$", re.M)


@dataclass(frozen=True)
class Passage:
    doc_id: str
    tm: str
    page: int
    page_tm: str
    texte: str
    score: float

    @property
    def citation(self) -> str:
        return f"{self.tm}, p. {self.page_tm or self.page}"


class Manuels:
    def __init__(self, fichier_pages: Path):
        self.pages = [json.loads(ligne) for ligne in fichier_pages.read_text(encoding="utf-8").splitlines() if ligne]
        self._index: dict[tuple[str, ...], IndexBM25] = {}

    def _index_de(self, documents: tuple[str, ...]) -> tuple[IndexBM25, list[dict]]:
        pages = [p for p in self.pages if p["doc_id"] in documents]
        if documents not in self._index:
            fragments = [Fragment(f"{p['doc_id']}#p{p['page']}", p["doc_id"], p["page"], p["page"],
                                  _ENTETE.sub("", p["texte"])) for p in pages]
            self._index[documents] = IndexBM25(fragments)
        return self._index[documents], pages

    def chercher(self, requete_en: str, documents: list[str], k: int = 3) -> list[Passage]:
        if not documents:
            return []
        index, pages = self._index_de(tuple(sorted(documents)))
        par_id = {f"{p['doc_id']}#p{p['page']}": p for p in pages}
        sortie = []
        for frag, score in index.rechercher(requete_en, k):
            p = par_id[frag.id]
            sortie.append(Passage(p["doc_id"], p["tm"], p["page"], p["page_tm"], frag.texte, round(score, 3)))
        return sortie


class RechercheManuel:
    """Traduit la question si besoin, puis cherche dans les manuels du modèle de la machine."""

    def __init__(self, manuels: Manuels, registre, llm=None):
        self.manuels, self.registre, self.llm = manuels, registre, llm

    @cached_property
    def _documents(self) -> dict[str, list[str]]:
        par_modele = {m: [d.replace(" ", "-") for d in (mod.documents or [])] for m, mod in self.registre.modeles.items()}
        return {m.id: par_modele.get(m.modele, []) for m in self.registre.machines}

    def requete_anglaise(self, question: str, langue: str) -> str:
        """Termes du glossaire (deux fois : ils pèsent plus) + mots-clés anglais proposés par le LLM."""
        glossaire = " ".join(termes_du_glossaire(question))
        glossaire = f"{glossaire} {glossaire}".strip()
        if self.llm is None:
            return f"{glossaire} {question}".strip()
        texte, _ = self.llm.completer([{"role": "system", "content": CONSIGNE_TRADUCTION},
                                       {"role": "user", "content": question}])
        mots = re.findall(r"[A-Za-z0-9-]+", texte)[:10]  # un petit modèle peut s'emballer : on borne
        return f"{glossaire} {' '.join(mots) or question}".strip()

    def chercher(self, question: str, langue: str, machine_id: str | None, k: int = 3) -> tuple[str, list[Passage]]:
        requete = self.requete_anglaise(question, langue)
        return requete, self.manuels.chercher(requete, self._documents.get(machine_id or "", []), k)
