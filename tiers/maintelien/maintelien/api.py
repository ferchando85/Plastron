"""API FastAPI et interface web de MainteLien.

Points d'accès :
- POST /question {texte, langue?} : réponse assemblée (fiche → étapes du manuel → OT), en JSON,
  avec les sections séparées et le rendu Markdown ;
- GET /fiche/{machine_id}?langue=fr : la fiche telle qu'elle est stockée (``format=texte`` donne
  le fichier YAML brut, octet par octet) ; 404 si aucune fiche n'existe ;
- GET /ot/{ot_id} : un ordre de travail synthétique ;
- GET /sante : état du service (générateur, source des pages, fiches disponibles) ;
- GET / : page web en français (fichier statique, sans cadriciel JavaScript).

Lancement : ``uvicorn maintelien.api:app``. Le générateur se choisit avec la variable
MAINTELIEN_GENERATEUR : « ollama » (défaut, utilisé seulement s'il est joignable),
« factice » (essais, sans LLM) ou « aucun ».
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from maintelien.assemble import MESSAGE_AUCUNE_FICHE, Reponse, rendre_markdown
from maintelien.fiches import LANGUES, lister_fiches, servir_fiche
from maintelien.generate import MODELE_DEFAUT, extraire_citations
from maintelien.systeme import ClientFactice, Systeme, client_par_defaut

STATIQUE = Path(__file__).resolve().parent / "statique"
MAX_CARACTERES = 2000


class Question(BaseModel):
    texte: str = Field(min_length=1, max_length=MAX_CARACTERES)
    langue: str | None = Field(default=None, description="fr, es ou en ; détectée si absente")


def _systeme_par_defaut() -> tuple[Systeme, str]:
    choix = os.environ.get("MAINTELIEN_GENERATEUR", "ollama").strip().lower()
    modele = os.environ.get("MAINTELIEN_MODELE", MODELE_DEFAUT)
    if choix == "factice":
        return Systeme(client=ClientFactice()), "factice (sans LLM)"
    if choix == "aucun":
        return Systeme(client=None), "aucun"
    client = client_par_defaut(modele)
    if client is None:
        return Systeme(client=None), f"aucun (Ollama injoignable ou modèle {modele} absent)"
    return Systeme(client=client), f"ollama {modele}"


def reponse_en_json(rep: Reponse, secondes: dict[str, float] | None = None) -> dict:
    f = rep.fiche
    etapes = None
    if rep.etapes_manuel is not None:
        etapes = {
            "texte": rep.etapes_manuel,
            "filtrees": rep.etapes_filtrees,
            "citations": [{"document": d, "page": p} for d, p in extraire_citations(rep.etapes_manuel)],
        }
    return {
        "langue": rep.langue,
        "intention": rep.intention,
        "statut": rep.statut,
        "machine": {"statut": rep.identification.statut, "machine_id": rep.identification.machine_id,
                    "candidates": rep.identification.candidates},
        "sections": rep.ordre,
        "message": rep.message,
        "fiche": None if f is None else {
            "machine_id": f.machine_id, "langue": f.langue, "langue_demandee": f.langue_demandee,
            "version": f.version, "date": f.date, "statut": f.statut, "avertissement": f.avertissement,
            "avis": f.avis, "entete": f.entete, "corps": f.corps,
        },
        "liens_fiches": rep.liens_fiches,
        "etapes": etapes,
        "ot": rep.ot,
        "markdown": rendre_markdown(rep),
        "secondes": None if secondes is None else {k: round(v, 4) for k, v in secondes.items()},
    }


def creer_app(systeme: Systeme | None = None, generateur: str | None = None) -> FastAPI:
    """Crée l'application. Sans système fourni, il est construit au premier appel."""
    app = FastAPI(title="MainteLien", description="Manuel, fiche de cadenassage et ordres de travail, reliés.",
                  version="0.1.0")
    etat: dict = {"systeme": systeme, "generateur": generateur or ("fourni" if systeme else None)}

    def obtenir() -> Systeme:
        if etat["systeme"] is None:
            etat["systeme"], etat["generateur"] = _systeme_par_defaut()
        return etat["systeme"]

    @app.get("/", include_in_schema=False)
    def accueil():
        return FileResponse(STATIQUE / "index.html", media_type="text/html; charset=utf-8")

    @app.get("/sante")
    def sante():
        s = obtenir()
        return {
            "statut": "ok",
            "generateur": etat["generateur"],
            "source_pages": s.source_pages,
            "pages_indexees": len(s.pages),
            "ot_synthetiques": len(s.ots),
            "machines": [m.id for m in s.registre.machines],
            "fiches": sorted(p.name for p in lister_fiches()),
        }

    @app.post("/question")
    def question(q: Question):
        if q.langue is not None and q.langue not in LANGUES:
            raise HTTPException(422, f"langue inconnue : {q.langue} (fr, es ou en)")
        if not q.texte.strip():
            raise HTTPException(422, "question vide")
        rep, secondes = obtenir().repondre(q.texte, langue=q.langue)
        return reponse_en_json(rep, secondes)

    @app.get("/fiche/{machine_id}")
    def fiche(machine_id: str, langue: str = Query("fr", pattern="^(fr|es|en)$"),
              format: str = Query("json", pattern="^(json|texte)$")):
        servie = servir_fiche(machine_id, langue)
        if servie is None:
            raise HTTPException(404, MESSAGE_AUCUNE_FICHE.get(langue, MESSAGE_AUCUNE_FICHE["fr"]))
        if format == "texte":
            return PlainTextResponse(servie.corps, media_type="text/plain; charset=utf-8")
        return {
            "machine_id": servie.machine_id, "langue": servie.langue, "langue_demandee": servie.langue_demandee,
            "version": servie.version, "date": servie.date, "statut": servie.statut,
            "avertissement": servie.avertissement, "avis": servie.avis, "revise_par": servie.revise_par,
            "entete": servie.entete, "corps": servie.corps,
        }

    @app.get("/ot/{ot_id}")
    def ordre_de_travail(ot_id: str):
        ot = next((o for o in obtenir().ots if o["ot_id"] == ot_id), None)
        if ot is None:
            raise HTTPException(404, f"OT inconnu : {ot_id}")
        return {**ot, "synthetique": True}

    return app


app = creer_app()
