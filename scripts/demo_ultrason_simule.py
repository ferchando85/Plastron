"""Démonstration de bout en bout du greffon `ultrason_simule` (DONNÉES SIMULÉES, aucune mesure réelle).

Le script joue le rôle du pont Web Bluetooth du téléphone : pour chaque point de mesure du scénario, il envoie au serveur
une photo (étiquette QR « REPERE-NN » générée) puis la trame GATT de 12 octets du capteur simulé, par le même
WebSocket que le téléphone. Il mesure le délai entre l'envoi de la trame et l'annonce (texte, puis premier son)
et vérifie l'association lecture ↔ point de mesure vu.

Trois séries : le bon point est visible (30 lectures) ; un autre point est visible (10) ; aucune image (10).
La liaison radio BLE elle-même n'est pas mesurée ici (il faut le téléphone).

  python scripts/demo_ultrason_simule.py   # synthèse vocale Piper réelle ; LLM et reconnaissance vocale factices
"""
from __future__ import annotations

import base64
import csv
import io
import json
import statistics
import sys
import time
from pathlib import Path

import segno
from fastapi.testclient import TestClient
from PIL import Image

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron import protocole as P  # noqa: E402
from plastron.app import Moteurs, creer_app  # noqa: E402
from plastron.capteurs import ble  # noqa: E402
from plastron.capteurs.ultrason_simule import ANOMALIES, REPERES, UltrasonSimule  # noqa: E402
from plastron.config import Config  # noqa: E402
from plastron.llm import LLMFactice  # noqa: E402


class STTInutile:
    def transcrire(self, audio, langue=None):
        raise RuntimeError("pas de parole dans cette démonstration")


def image_repere(n: int) -> bytes:
    fond = Image.new("RGB", (640, 480), (120, 118, 110))
    t = io.BytesIO()
    segno.make(f"REPERE-{n:02d}", error="m").save(t, kind="png", scale=8, border=3)
    fond.paste(Image.open(io.BytesIO(t.getvalue())).convert("RGB"), (210, 130))
    t = io.BytesIO()
    fond.save(t, "JPEG", quality=80)
    return t.getvalue()


def centile(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))], 1)


def main() -> int:
    tts = None
    if "--tts-factice" in sys.argv:
        from plastron.voix.tts import SynthetiseurFactice
        tts = SynthetiseurFactice()
    moteurs = Moteurs(Config.depuis_environnement(), stt=STTInutile(), tts=tts, llm=LLMFactice("—"))
    capteur = UltrasonSimule()
    capteur.connecter()
    lignes, seq = [], 0
    plan = [("visible", n) for _ in range(3) for n in REPERES] + [("autre", n) for n in REPERES] + \
           [("sans_image", n) for n in REPERES]
    with TestClient(creer_app(moteurs)).websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "evenement", "nom": "bonjour"}))
        ws.receive_text()
        for serie, n in plan:
            capteur.positionner(n)
            mesure = capteur.lire()
            seq += 1
            trame = ble.encoder(mesure, seq)
            if serie == "visible":
                ws.send_bytes(P.encoder_binaire(P.IMAGE, image_repere(n)))
            elif serie == "autre":
                ws.send_bytes(P.encoder_binaire(P.IMAGE, image_repere(n % 10 + 1)))
            t0 = time.perf_counter()
            ws.send_text(json.dumps({"type": "evenement", "nom": "capteur",
                                     "trame": base64.b64encode(trame).decode()}))
            sortie, t_texte, t_son = None, None, None
            while t_son is None:
                m = ws.receive()
                if m.get("text"):
                    d = json.loads(m["text"])
                    if d["type"] == "sortie":
                        sortie, t_texte = d, time.perf_counter()
                elif m.get("bytes"):
                    t_son = time.perf_counter()
            # vider l'audio restant de cette annonce
            ws.send_text(json.dumps({"type": "evenement", "nom": "bonjour"}))
            while True:
                m = ws.receive()
                if m.get("text") and json.loads(m["text"]).get("type") == "etat":
                    break
            meta = sortie["meta"]
            attendu = {"visible": "vue", "autre": "non_vue", "sans_image": "sans_image"}[serie]
            lignes.append({
                "serie": serie, "repere": n, "valeur_mm": meta["valeur"], "indication": int(meta["indication"]),
                "indication_attendue": int(n in ANOMALIES), "association": meta["association"],
                "association_attendue": attendu, "dit_simulee": int("simulée" in sortie["texte"].lower()),
                "texte_ms": round((t_texte - t0) * 1000, 1), "premier_son_ms": round((t_son - t0) * 1000, 1),
                "texte": sortie["texte"],
            })
            if serie == "sans_image":
                pass
    sortie_dir = RACINE / "resultats" / "capteurs"
    sortie_dir.mkdir(parents=True, exist_ok=True)
    with (sortie_dir / "demo_ultrason_simule.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    texte_ms = [x["texte_ms"] for x in lignes]
    son_ms = [x["premier_son_ms"] for x in lignes]
    resume = {
        "nature": "DÉMONSTRATION SIMULÉE : capteur à ultrasons simulé (données synthétiques, scénario écrit), "
                  "images QR générées, WebSocket local ; la liaison BLE n'est pas mesurée",
        "date": time.strftime("%Y-%m-%d"), "machine": "Mac mini M4 Pro (synthèse vocale sur processeur)",
        "synthese_vocale": "factice" if tts is not None else "Piper (réelle)",
        "n_lectures": len(lignes), "taille_trame_octets": ble.TAILLE,
        "annonces_disant_simulee": sum(x["dit_simulee"] for x in lignes),
        "indications_correctes": sum(x["indication"] == x["indication_attendue"] for x in lignes),
        "associations_correctes": sum(x["association"] == x["association_attendue"] for x in lignes),
        "par_serie": {s: {"n": sum(x["serie"] == s for x in lignes),
                          "associations_correctes": sum(x["serie"] == s and x["association"] == x["association_attendue"]
                                                        for x in lignes)}
                      for s in ("visible", "autre", "sans_image")},
        "delai_trame_vers_texte_ms": {"p50": centile(texte_ms, 0.5), "p95": centile(texte_ms, 0.95)},
        "delai_trame_vers_premier_son_ms": {"p50": centile(son_ms, 0.5), "p95": centile(son_ms, 0.95),
                                            "moyenne": round(statistics.mean(son_ms), 1)},
    }
    (sortie_dir / "demo_ultrason_simule.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
