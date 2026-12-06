"""Serveur Plastron : page web du téléphone (phase 0) et WebSocket /ws (téléphone et broche).

  python -m plastron.app --hote 0.0.0.0 --port 8443 --certificat cert.pem --cle cle.pem

Le micro du téléphone exige une page sécurisée (HTTPS) : voir docs/reproduire.md. Le serveur
n'est pas exposé à Internet ; il est prévu pour le réseau local ou un tunnel.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import logging
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from plastron import protocole as P
from plastron.capteurs import annonce, ble
from plastron.config import RACINE, Config
from plastron.journal import Journal
from plastron.pipeline import Chrono, Pipeline
from plastron.voix.audio import pcm16_vers_float

journal = logging.getLogger("plastron")
CLIENT_WEB = RACINE / "clients" / "web"
FRAICHEUR_IMAGE_S = 3.0


class Moteurs:
    """Modèles chargés une seule fois pour tout le serveur."""

    def __init__(self, config: Config, stt=None, tts=None, llm=None, fabrique_session=None):
        self.config = config
        if stt is None:
            from plastron.voix.stt import Reconnaisseur
            stt = Reconnaisseur(config.modele_stt, str(config.dossier_modeles / "whisper"))
        if tts is None:
            from plastron.voix.tts import Synthetiseur
            tts = Synthetiseur(config.dossier_modeles / "piper")
        if llm is None:
            from plastron.llm import ClientLLM
            llm = ClientLLM(modele=config.modele_llm)
        self.stt, self.tts, self.llm = stt, tts, llm
        self.pipeline = Pipeline(stt, tts)
        if fabrique_session is None:
            fabrique_session = session_par_defaut
        self.fabrique_session = fabrique_session
        self.journal = Journal(config.journal) if config.journal else Journal()
        self.identifieur = identifieur_par_defaut(config, llm)
        self.recherche = None
        if config.corpus and Path(config.corpus).is_file():
            from plastron.outils.manuel import Manuels, RechercheManuel

            self.recherche = RechercheManuel(Manuels(Path(config.corpus)), self.identifieur.registre, llm)


def identifieur_par_defaut(config: Config, llm):
    """Cascade QR → plaque → visuel → parole. La voie visuelle exige un encodeur ONNX et un index construits
    (modeles/vision/<encodeur>.onnx et modeles/vision/index_<encodeur>.npy|json) ; sinon elle est sautée."""
    from plastron.outils.identification import IdentifieurCascade

    encodeur = index = None
    dossier = config.dossier_modeles / "vision"
    nom = config.encodeur_visuel
    if (dossier / f"{nom}.onnx").is_file() and (dossier / f"index_{nom}.npy").is_file():
        from plastron.vision.embeddings import Encodeur, IndexVisuel

        encodeur = Encodeur(dossier / f"{nom}.onnx", nom)
        index = IndexVisuel.charger(dossier / f"index_{nom}")
    return IdentifieurCascade(llm=llm, encodeur=encodeur, index=index)


def session_par_defaut(moteurs: Moteurs):
    from plastron.outils.repondeur import RepondeurLibre
    from plastron.session import Session

    identifieur = getattr(moteurs, "identifieur", None)
    from plastron.continu import VerificateurEtape

    return Session(identifieur=identifieur, repondeur=RepondeurLibre(moteurs.llm, getattr(moteurs, "recherche", None)),
                   journal=moteurs.journal, verificateur=VerificateurEtape(moteurs.llm))


def creer_app(moteurs: Moteurs) -> FastAPI:
    app = FastAPI(title="Plastron")

    @app.get("/")
    def accueil():
        return FileResponse(CLIENT_WEB / "index.html")

    @app.get("/sw.js")
    def service_worker():
        return FileResponse(CLIENT_WEB / "sw.js", media_type="application/javascript")

    @app.get("/sante")
    def sante():
        return {"etat": "ok", "dorsal": moteurs.config.dorsal, "protocole": P.VERSION}

    @app.post("/mesures-client")
    async def mesures_client(mesure: dict):
        # Latences mesurées par le téléphone (bouton relâché → premier son joué), pour E1.
        dossier = moteurs.config.dossier_modeles.parent / "mesures"
        dossier.mkdir(parents=True, exist_ok=True)
        with (dossier / "latence_client.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({**mesure, "recu": time.time()}, ensure_ascii=False) + "\n")
        return JSONResponse({"ok": True})

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        boucle = asyncio.get_running_loop()
        file: asyncio.Queue = asyncio.Queue()
        session = moteurs.fabrique_session(moteurs)
        audio = bytearray()
        images: list[bytes] = []
        travail: asyncio.Task | None = None
        observation: asyncio.Task | None = None
        derniere_image: list = []  # (horodatage, jpeg) de la dernière image, pour une lecture de capteur
        compte = {"recues": 0, "analysees": 0}  # mode continu : images reçues et images réellement analysées

        async def expediteur():
            while True:
                genre, objet = await file.get()
                if genre == "texte":
                    await socket.send_text(objet)
                else:
                    await socket.send_bytes(objet)

        def emettre(genre, objet):
            if genre == "transcription":
                msg = ("texte", P.encoder_texte("transcription", texte=objet.texte, langue=objet.langue,
                                                 confiance=round(objet.confiance, 3)))
            elif genre == "sortie":
                msg = ("texte", P.encoder_texte("sortie", texte=objet.texte, langue=objet.langue,
                                                 origine=objet.origine, genre=objet.genre, dire=objet.dire,
                                                 meta=objet.meta))
            elif genre == "audio":
                msg = ("binaire", P.encoder_audio_out(objet.pcm16, objet.taux))
            else:
                msg = ("texte", P.encoder_texte(genre, **objet))
            boucle.call_soon_threadsafe(file.put_nowait, msg)

        def tour(son: bytes, imgs: list[bytes], chrono: Chrono):
            resultat = moteurs.pipeline.tour(session, pcm16_vers_float(son), imgs, emettre, chrono)
            emettre("fin_tour", {"chrono_ms": resultat.chrono})

        envoi = asyncio.create_task(expediteur())
        try:
            while True:
                msg = await socket.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    trame = P.decoder_binaire(msg["bytes"])
                    if trame.type == P.AUDIO:
                        audio.extend(trame.charge)
                    elif trame.type == P.IMAGE:
                        images.append(trame.charge)
                        derniere_image[:] = [(time.monotonic(), trame.charge)]
                        images[:] = images[-3:]
                        if getattr(session, "mode", "demande") == "continu":
                            compte["recues"] += 1
                            libre = (travail is None or travail.done()) and (observation is None or observation.done())
                            if libre:  # une image à la fois : les autres sont ignorées pendant l'analyse
                                compte["analysees"] += 1
                                observation = asyncio.create_task(asyncio.to_thread(
                                    moteurs.pipeline.observer, session, trame.charge, emettre))
                                emettre("continu", dict(compte))
                    continue
                evt = P.decoder_texte(msg["text"])
                if evt.get("type") != "evenement":
                    continue
                if evt["nom"] == "debut_parole":
                    audio.clear()
                elif evt["nom"] == "fin_parole":
                    chrono = Chrono()
                    son, imgs = bytes(audio), list(images)
                    audio.clear()
                    images.clear()
                    if travail and not travail.done():
                        await travail
                    travail = asyncio.create_task(asyncio.to_thread(tour, son, imgs, chrono))
                elif evt["nom"] == "mode" and hasattr(session, "mode"):
                    session.mode = "continu" if evt.get("valeur") == "continu" else "demande"
                elif evt["nom"] == "capteur":  # trame GATT relayée par le pont Web Bluetooth du téléphone
                    try:
                        _, mesure = ble.decoder(base64.b64decode(evt.get("trame", "")), time.time())
                    except ValueError as e:
                        await file.put(("texte", P.encoder_texte("erreur", message=str(e))))
                        continue
                    # Seule une image reçue depuis la lecture précédente, il y a moins de FRAICHEUR_IMAGE_S, compte.
                    fraiche = derniere_image and time.monotonic() - derniere_image[0][0] <= FRAICHEUR_IMAGE_S
                    vues = annonce.reperes_vus(derniere_image[0][1]) if fraiche else None
                    derniere_image.clear()
                    sortie = annonce.annoncer(mesure, vues, getattr(session, "langue", "fr"))
                    if hasattr(session, "journal"):
                        session.journal.noter(session.id, "capteur", getattr(session, "machine_id", None), **sortie.meta)
                    await asyncio.to_thread(moteurs.pipeline.dire, sortie, emettre)
                elif evt["nom"] == "bonjour":
                    await file.put(("texte", P.encoder_texte("etat", etat="pret", protocole=P.VERSION)))
        except WebSocketDisconnect:
            pass
        finally:
            if travail:
                await asyncio.gather(travail, return_exceptions=True)
            envoi.cancel()

    if moteurs.config.collecte:
        from plastron.collecte import routeur

        app.include_router(routeur(Path(moteurs.config.collecte)))
    if CLIENT_WEB.is_dir():
        app.mount("/client", StaticFiles(directory=CLIENT_WEB), name="client")
    return app


def images_en_base64(images: list[bytes]) -> list[str]:
    return [base64.b64encode(i).decode() for i in images]


def principal():
    p = argparse.ArgumentParser(description="Serveur Plastron")
    p.add_argument("--hote", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--certificat")
    p.add_argument("--cle")
    a = p.parse_args()
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    moteurs = Moteurs(Config.depuis_environnement())
    moteurs.stt.transcrire(np.zeros(16000, dtype=np.float32))  # préchauffage
    uvicorn.run(creer_app(moteurs), host=a.hote, port=a.port, ssl_certfile=a.certificat, ssl_keyfile=a.cle,
                ws_max_size=8 * 1024 * 1024)


if __name__ == "__main__":
    principal()
