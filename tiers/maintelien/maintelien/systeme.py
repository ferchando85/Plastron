"""Système complet : relie l'assembleur aux sources réelles (pages des TM, OT, LLM local).

Ce module construit les trois fonctions injectées dans ``maintelien.assemble.repondre`` :
- recherche : BM25 sur les pages des TM du modèle de la machine. La base des TM
  (data/raw/maintelien.sqlite, produite par scripts/build_indexes.py) est utilisée si elle
  existe ; sinon, repli sur des pseudo-pages tirées des tableaux de dépannage
  (data/diagnostics), et ce repli est indiqué dans ``Systeme.source_pages`` ;
- générateur : ``maintelien.generate.generer`` avec un client LLM (Ollama en local) ou,
  pour les essais, un client factice qui ne mesure pas la qualité de la génération ;
- OT liées : OT ouvertes de la machine et OT passées semblables (jeu de construction,
  ordres de travail synthétiques).

Le temps passé dans chaque étape est mesuré à chaque question (``Chronometre``).
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from maintelien.assemble import Reponse, repondre
from maintelien.diagnostics import charger_entrees
from maintelien.generate import MODELE_DEFAUT, URL_OLLAMA_DEFAUT, ClientOllama, Passage, generer
from maintelien.machines import Registre, charger_registre
from maintelien.sources import lire_sources
from maintelien.work_orders import IndexOT, IndexPages, PageTM, charger_ots, pages_depuis_base, pages_depuis_diagnostics

RACINE = Path(__file__).resolve().parents[1]
BASE_TM = RACINE / "data" / "raw" / "maintelien.sqlite"
OT_CONSTRUCTION = RACINE / "data" / "work_orders" / "build.jsonl"
SOURCES = RACINE / "data" / "sources.csv"

SOURCE_BASE = "base_tm"
SOURCE_REPLI = "repli_diagnostics"
ETAPES = ("regles", "recherche", "generation", "ot", "total")
ETATS_OUVERTS = ("ouvert", "en_cours", "en cours")


class ClientFactice:
    """Remplace le LLM pour les essais : une phrase fixe dans la langue demandée, qui cite le premier passage.

    Ne mesure PAS la qualité de la génération ; sert à vérifier la chaîne de bout en bout.
    """

    _PHRASES = {
        "Réponds en": "Réponse factice (sans LLM) : consulter le passage du manuel {c}.",
        "Responde en": "Respuesta ficticia (sin LLM): consultar el pasaje del manual {c}.",
        "Answer in": "Placeholder answer (no LLM): see the manual passage {c}.",
    }

    def completer(self, prompt: str) -> str:
        m = re.search(r"--- \S+ 1 \| (\[[^\]]+\])", prompt)
        citation = m.group(1) if m else ""
        for consigne, phrase in self._PHRASES.items():
            if consigne in prompt:
                return phrase.format(c=citation)
        return "?"


def ollama_joignable(url: str | None = None, modele: str | None = None, delai: float = 3.0) -> bool:
    """Vrai si Ollama répond et, si un modèle est donné, s'il est téléchargé."""
    import requests

    url = url or os.environ.get("OLLAMA_HOST", URL_OLLAMA_DEFAUT)
    url = url if url.startswith("http") else f"http://{url}"
    try:
        r = requests.get(f"{url.rstrip('/')}/api/tags", timeout=delai)
        r.raise_for_status()
    except requests.RequestException:
        return False
    if modele is None:
        return True
    presents = {m.get("name") for m in r.json().get("models", [])}
    return modele in presents or f"{modele}:latest" in presents


@dataclass
class Chronometre:
    """Secondes passées dans chaque étape pour une question."""

    secondes: dict[str, float] = field(default_factory=lambda: dict.fromkeys(ETAPES, 0.0))

    def mesurer(self, etape: str, fonction):
        def enveloppe(*args, **kwargs):
            t0 = time.perf_counter()
            try:
                return fonction(*args, **kwargs)
            finally:
                self.secondes[etape] += time.perf_counter() - t0
        return enveloppe


def libelles_tm(chemin: Path = SOURCES) -> dict[str, str]:
    """doc_id (« TM-9-6115-645-10 ») → libellé cité (« TM 9-6115-645-10 »)."""
    try:
        return {s["id"]: s["tm"] for s in lire_sources(chemin)}
    except FileNotFoundError:
        return {}


def normaliser_ot(ot: dict, type_lien: str, score: float | None = None) -> dict:
    """OT au format affiché (les OT synthétiques ont des champs en espagnol : texto, estado, fecha)."""
    return {
        "ot_id": ot["ot_id"], "machine_id": ot.get("machine_id"), "texte": ot.get("texto", ot.get("texte", "")),
        "etat": ot.get("estado", ot.get("etat", "")), "date": ot.get("fecha", ot.get("date", "")),
        "priorite": ot.get("prioridad", ot.get("priorite", "")), "lien": type_lien,
        "score": None if score is None else round(float(score), 3),
        "url": f"/ot/{ot['ot_id']}", "synthetique": True,
    }


class Systeme:
    """Tout ce qu'il faut pour répondre à une question : registre, index, OT et générateur."""

    def __init__(self, registre: Registre | None = None, pages: list[PageTM] | None = None,
                 ots: list[dict] | None = None, client=None, k_passages: int = 5, k_ot: int = 3,
                 base_tm: Path = BASE_TM, max_caracteres: int = 3000):
        self.registre = registre or charger_registre()
        if pages is None:
            if base_tm.is_file():
                pages, self.source_pages = pages_depuis_base(base_tm), SOURCE_BASE
            else:
                pages, self.source_pages = pages_depuis_diagnostics(charger_entrees()), SOURCE_REPLI
        else:
            self.source_pages = "fournies"
        self.pages = pages
        self.index_pages = IndexPages(pages) if pages else None
        self._par_reference = {}
        for p in pages:
            self._par_reference.setdefault(p.reference, p)
        self.ots = charger_ots(OT_CONSTRUCTION) if ots is None else ots
        connus = {m.id for m in self.registre.machines}
        self.ots = [o for o in self.ots if o.get("machine_id") in connus]
        self.index_ot = IndexOT(self.ots, self.registre) if self.ots else None
        self.client = client
        self.k_passages, self.k_ot, self.max_caracteres = k_passages, k_ot, max_caracteres
        self.libelles = libelles_tm()

    # ------------------------------------------------------------------ fonctions injectées

    def recherche(self, question: str, machine_id: str, langue: str) -> list[Passage]:
        if self.index_pages is None:
            return []
        machine = self.registre.machine(machine_id)
        documents = self.registre.modeles[machine.modele].documents if machine else None
        passages = []
        for reference, _ in self.index_pages.rechercher(question, documents, self.k_passages):
            page = self._par_reference[reference]
            passages.append(Passage(document=self.libelles.get(page.doc_id, page.doc_id), pages=(page.etiquette,),
                                    texte=page.texte[: self.max_caracteres]))
        return passages

    def generateur(self, question: str, langue: str, passages: list) -> str:
        return generer(question, passages, self.client, langue=langue).texte

    def ot_liees(self, question: str, machine_id: str) -> list[dict]:
        """OT ouvertes de la machine (les plus récentes), puis OT passées semblables de la même machine."""
        de_la_machine = [o for o in self.ots if o.get("machine_id") == machine_id]
        ouvertes = sorted((o for o in de_la_machine if o.get("estado") in ETATS_OUVERTS),
                          key=lambda o: o.get("fecha", ""), reverse=True)[: self.k_ot]
        liees = [normaliser_ot(o, "ouverte") for o in ouvertes]
        vus = {o["ot_id"] for o in liees}
        if self.index_ot is not None:
            modele = self.registre.machine(machine_id).modele
            for o, score in self.index_ot.semblables(question, modele, k=len(self.ots)):
                if o.get("machine_id") != machine_id or o["ot_id"] in vus:
                    continue
                liees.append(normaliser_ot(o, "semblable", score))
                vus.add(o["ot_id"])
                if len(liees) >= 2 * self.k_ot:
                    break
        return liees

    # ------------------------------------------------------------------ réponse

    def repondre(self, question: str, langue: str | None = None) -> tuple[Reponse, dict[str, float]]:
        """Répond à une question et renvoie aussi les secondes passées par étape."""
        chrono = Chronometre()
        generateur = chrono.mesurer("generation", self.generateur) if self.client is not None else None
        recherche = chrono.mesurer("recherche", self.recherche)
        ot = chrono.mesurer("ot", lambda machine_id: self.ot_liees(question, machine_id))
        t0 = time.perf_counter()
        rep = repondre(question, self.registre, generateur=generateur, recherche=recherche, ot=ot, langue=langue)
        total = time.perf_counter() - t0
        s = chrono.secondes
        s["total"] = total
        s["regles"] = max(0.0, total - s["recherche"] - s["generation"] - s["ot"])
        return rep, s


def client_par_defaut(modele: str = MODELE_DEFAUT, factice: bool = False):
    """Ollama si joignable avec le modèle demandé, sinon None (l'appelant décide du repli)."""
    if factice:
        return ClientFactice()
    if ollama_joignable(modele=modele):
        return ClientOllama(modele=modele)
    return None
