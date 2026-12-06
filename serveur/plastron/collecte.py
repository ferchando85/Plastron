"""Collecte de données personnelles de Fernando, sur le réseau local seulement : photos d'équipements (D3)
et phrases lues à voix haute (D7). Les fichiers restent sur le serveur, hors du dépôt git.

Les photos ne doivent montrer aucune personne (PLAN, 15). Rien n'est envoyé ailleurs.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from plastron.config import RACINE

NOM_VALIDE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def routeur(dossier: Path) -> APIRouter:
    r = APIRouter()
    web = RACINE / "clients" / "web"

    @r.get("/capture")
    def page_capture():
        return FileResponse(web / "capture.html")

    @r.get("/enregistrer")
    def page_enregistrer():
        return FileResponse(web / "enregistrer.html")

    @r.get("/collecte/phrases")
    def phrases():
        lignes = (RACINE / "data" / "eval" / "phrases_stt.jsonl").read_text(encoding="utf-8").splitlines()
        return JSONResponse([json.loads(x) for x in lignes])

    @r.get("/collecte/etat")
    def etat():
        photos = {d.name: len(list(d.glob("*.jpg"))) for d in sorted((dossier / "photos").glob("*")) if d.is_dir()}
        voix = {d.name: len(list(d.glob("*.wav"))) for d in sorted((dossier / "voix").glob("*")) if d.is_dir()}
        return {"photos": photos, "voix": voix}

    @r.post("/collecte/photo")
    async def photo(requete: Request, equipement: str):
        if not NOM_VALIDE.match(equipement):
            raise HTTPException(400, "nom d'équipement : lettres, chiffres, - et _ seulement")
        corps = await requete.body()
        if not corps.startswith(b"\xff\xd8") or len(corps) > 5_000_000:
            raise HTTPException(400, "JPEG attendu (5 Mo au plus)")
        d = dossier / "photos" / equipement
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{time.time_ns()}.jpg").write_bytes(corps)
        return {"ok": True, "n": len(list(d.glob("*.jpg")))}

    @r.post("/collecte/voix")
    async def voix(requete: Request, phrase: str, condition: str):
        if not NOM_VALIDE.match(phrase) or condition not in ("silence", "bruit"):
            raise HTTPException(400, "paramètres invalides")
        corps = await requete.body()
        if not corps.startswith(b"RIFF") or len(corps) > 5_000_000:
            raise HTTPException(400, "WAV attendu")
        d = dossier / "voix" / condition
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{phrase}.wav").write_bytes(corps)
        return {"ok": True, "n": len(list(d.glob("*.wav")))}

    return r
