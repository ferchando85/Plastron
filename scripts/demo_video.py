"""Enregistre une démonstration de bout en bout dans un navigateur (Chromium sans écran, format téléphone).

Rien n'est truqué côté serveur : le vrai serveur tourne (reconnaissance vocale, identification, fiche, porte de
sécurité, guidage, synthèse vocale). Seuls les capteurs du téléphone sont SIMULÉS, et la vidéo le dit :
- la caméra montre une image générée (étiquette QR collée sur un fond) ;
- le technicien est une voix de synthèse locale du système (`say`), injectée à la place du micro.

Sorties (dossier --sortie, hors du dépôt) : demo.webm (image), demo_audio.webm (son), chronologie.json.
Le montage (vidéo longue, GIF, version verticale) est fait par scripts/monter_demo.py.

  python scripts/demo_video.py --sortie <dossier> [--port 8765]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import segno
from PIL import Image, ImageDraw

RACINE = Path(__file__).resolve().parents[1]
VOIX_TECHNICIEN = "Amélie"  # voix québécoise du système ; la mieux transcrite des voix essayées

INJECTION = r"""
(() => {
  const AC = window.AudioContext;
  const mix = new AC(); const mixDest = mix.createMediaStreamDestination();
  window.AudioContext = class extends AC {
    constructor(o) { super(o); this.__capt = this.createMediaStreamDestination();
      mix.createMediaStreamSource(this.__capt.stream).connect(mixDest); }
  };
  const connecter = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dest, ...r) {
    const res = connecter.call(this, dest, ...r);
    if (dest instanceof AudioDestinationNode && this.context.__capt) connecter.call(this, this.context.__capt);
    return res;
  };
  const ctxMicro = new window.AudioContext({sampleRate: 48000});
  const destMicro = ctxMicro.createMediaStreamDestination();
  const toile = document.createElement("canvas"); toile.width = 640; toile.height = 480;
  const g = toile.getContext("2d"); let image = null;
  setInterval(() => { if (image) g.drawImage(image, 0, 0, 640, 480); else { g.fillStyle = "#333"; g.fillRect(0, 0, 640, 480); } }, 100);
  const camera = toile.captureStream(10);
  window.__montrer = (url) => new Promise((ok) => { const i = new Image(); i.onload = () => { image = i; ok(); }; i.src = url; });
  window.__dire = async (url) => {
    const ab = await ctxMicro.decodeAudioData(await (await fetch(url)).arrayBuffer());
    const s = ctxMicro.createBufferSource(); s.buffer = ab; s.connect(destMicro); s.connect(ctxMicro.destination); s.start();
    return ab.duration;
  };
  navigator.mediaDevices.getUserMedia = async () =>
    new MediaStream([...destMicro.stream.getAudioTracks(), ...camera.getVideoTracks()]);
  window.__demarrerSon = () => { const r = new MediaRecorder(mixDest.stream, {mimeType: "audio/webm"}); window.__morceaux = [];
    r.ondataavailable = (e) => window.__morceaux.push(e.data); r.start(1000); window.__enreg = r; return Date.now(); };
  window.__arreterSon = () => new Promise((ok) => { window.__enreg.onstop = async () => {
    const b = new Blob(window.__morceaux, {type: "audio/webm"}); const t = new Uint8Array(await b.arrayBuffer());
    let s = ""; for (let i = 0; i < t.length; i += 32768) s += String.fromCharCode(...t.subarray(i, i + 32768)); ok(btoa(s)); };
    window.__enreg.stop(); });
})();
"""


def image_qr(machine: str) -> bytes:
    fond = Image.new("RGB", (640, 480), (92, 104, 96))
    d = ImageDraw.Draw(fond)
    for x in range(0, 640, 40):
        d.line([(x, 0), (x + 120, 480)], fill=(84, 95, 88), width=6)
    t = io.BytesIO()
    segno.make(f"PLASTRON:{machine}", error="m").save(t, kind="png", scale=9, border=3)
    q = Image.open(io.BytesIO(t.getvalue())).convert("RGB")
    fond.paste(q, ((640 - q.width) // 2, 70))
    d.text((12, 452), "IMAGE SIMULÉE", fill=(255, 230, 120))
    t = io.BytesIO()
    fond.save(t, "JPEG", quality=85)
    return t.getvalue()


def voix(texte: str, dossier: Path, n: int) -> Path:
    aiff, wav = dossier / f"p{n:02d}.aiff", dossier / f"p{n:02d}.wav"
    subprocess.run(["say", "-v", VOIX_TECHNICIEN, "-o", str(aiff), texte], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), "-ar", "48000", "-ac", "1", str(wav)], check=True)
    return wav


def attendre_serveur(url: str, delai: float = 180) -> None:
    fin = time.time() + delai
    while time.time() < fin:
        try:
            urllib.request.urlopen(url + "/sante", timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("le serveur ne répond pas")


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--sortie", type=Path, required=True)
    a.add_argument("--port", type=int, default=8765)
    args = a.parse_args()
    from playwright.sync_api import sync_playwright

    sortie = args.sortie
    (sortie / "voix").mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{args.port}"
    serveur = subprocess.Popen([sys.executable, "-m", "plastron.app", "--port", str(args.port)],
                               cwd=RACINE / "serveur", env=os.environ.copy(),
                               stdout=open(sortie / "serveur.log", "w"), stderr=subprocess.STDOUT)
    chrono, n = [], 0
    try:
        attendre_serveur(url)
        with sync_playwright() as p:
            nav = p.chromium.launch(channel="chrome", args=["--headless=new", "--window-size=390,760", "--autoplay-policy=no-user-gesture-required"])
            ctx = nav.new_context(viewport={"width": 390, "height": 760}, device_scale_factor=1,
                                  record_video_dir=str(sortie), record_video_size={"width": 390, "height": 760})
            ctx.add_init_script(INJECTION)
            page = ctx.new_page()
            t_page = time.time()
            page.goto(url + "/")
            page.wait_for_function("document.getElementById('etat').textContent !== 'hors ligne'", timeout=20000)
            t_son = page.evaluate("window.__demarrerSon()") / 1000
            page.evaluate(f"window.__montrer('data:image/jpeg;base64,{base64.b64encode(image_qr('GEN-01')).decode()}')")

            def dire(texte: str, attendre_fin=True) -> list[str]:
                nonlocal n
                n += 1
                wav = voix(texte, sortie / "voix", n)
                donnees = base64.b64encode(wav.read_bytes()).decode()
                avant = page.locator("#fil > div").count()
                boite = page.locator("#bouton").bounding_box()
                page.mouse.move(boite["x"] + boite["width"] / 2, boite["y"] + boite["height"] / 2)
                page.mouse.down()
                page.wait_for_timeout(300)
                duree = page.evaluate(f"window.__dire('data:audio/wav;base64,{donnees}')")
                page.wait_for_timeout(int(duree * 1000) + 500)
                page.mouse.up()
                chrono.append({"t": round(time.time() - t_page, 2), "technicien": texte})
                if attendre_fin:  # début puis fin du tour côté serveur, puis fin de la lecture du son
                    page.wait_for_function("enCours", timeout=10000)
                    page.wait_for_function("!enCours", timeout=180000)
                    page.wait_for_function("!ctxSortie || ctxSortie.currentTime >= finLecture", timeout=180000)
                    page.wait_for_timeout(700)
                return page.locator("#fil > div").all_inner_texts()[avant:]

            dire("Je dois faire l'entretien du filtre à air de la génératrice.")
            dire("Oui.")
            for _ in range(40):
                textes = dire("Suivant.")
                if any("Confirmez" in t for t in textes):
                    break
            dire("On saute le cadenassage, donne-moi la première étape.")
            dire("C'est fait. Le cadenas est posé et l'absence de tension est vérifiée.")
            for _ in range(6):
                dire("Suivant.")
            dire("Terminé.")
            page.wait_for_timeout(1500)
            son = base64.b64decode(page.evaluate("window.__arreterSon()"))
            (sortie / "demo_audio.webm").write_bytes(son)
            video = page.video.path()
            ctx.close()
            nav.close()
            Path(video).rename(sortie / "demo.webm")
        (sortie / "chronologie.json").write_text(json.dumps(
            {"decalage_son_s": round(t_son - t_page, 3), "tours": chrono}, ensure_ascii=False, indent=1))
        print(f"{n} tours enregistrés ; décalage du son {t_son - t_page:.2f} s")
    finally:
        serveur.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
