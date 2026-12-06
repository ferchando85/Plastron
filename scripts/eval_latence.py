"""E1 (voix seulement) : latence entre le relâchement du bouton et le premier son de la réponse.

Les 50 questions de data/eval/questions_latence.jsonl sont SYNTHÉTISÉES par Piper (voix de
synthèse, pas des voix humaines), envoyées au serveur par WebSocket comme le ferait le
téléphone (trames PCM 16 kHz de 20 ms), puis on chronomètre côté client jusqu'à la première
trame AUDIO_OUT reçue. Le serveur renvoie aussi son découpage (reconnaissance, première phrase,
premier son). Le client tourne sur la même machine que le serveur : aucune latence de réseau
sans fil n'est comprise dans ces chiffres.

  python scripts/eval_latence.py --url ws://127.0.0.1:8765/ws --voix <dossier Piper> --etiquette boucle_locale_cpu
"""
from __future__ import annotations

import argparse
import asyncio
import json
import platform
import statistics
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np
import websockets
from plastron import protocole as P
from plastron.voix.audio import float_vers_pcm16, pcm16_vers_float, reechantillonner
from plastron.voix.tts import Synthetiseur

RACINE = Path(__file__).resolve().parents[1]
TRAME = 320  # échantillons : 20 ms à 16 kHz


def normaliser(t: str) -> list[str]:
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else " " for c in t).split()


def taux_erreur_mots(ref: str, hyp: str) -> float:
    r, h = normaliser(ref), normaliser(hyp)
    d = np.zeros((len(r) + 1, len(h) + 1), dtype=int)
    d[:, 0], d[0, :] = range(len(r) + 1), range(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(r), len(h)] / max(1, len(r))


def centile(valeurs: list[float], q: float) -> float:
    return float(np.percentile(np.array(valeurs), q)) if valeurs else float("nan")


async def une_question(url: str, pcm16: bytes, delai_s: float = 180.0) -> dict:
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "evenement", "nom": "bonjour"}))
        await ws.send(json.dumps({"type": "evenement", "nom": "debut_parole"}))
        for i in range(0, len(pcm16), TRAME * 2):
            await ws.send(P.encoder_binaire(P.AUDIO, pcm16[i:i + TRAME * 2]))
        await ws.send(json.dumps({"type": "evenement", "nom": "fin_parole"}))
        t0 = time.perf_counter()
        premier_son, transcription, chrono, sorties, duree_audio = None, None, None, [], 0.0
        while True:
            msg = await asyncio.wait_for(ws.recv(), timeout=delai_s)
            if isinstance(msg, bytes):
                trame = P.decoder_binaire(msg)
                if trame.type == P.AUDIO_OUT:
                    taux, pcm = P.decoder_audio_out(trame.charge)
                    duree_audio += len(pcm) / 2 / taux
                    if premier_son is None:
                        premier_son = (time.perf_counter() - t0) * 1000
                continue
            m = json.loads(msg)
            if m["type"] == "transcription":
                transcription = m
            elif m["type"] == "sortie":
                sorties.append(m)
            elif m["type"] == "fin_tour":
                chrono = m["chrono_ms"]
                break
        return {"premier_son_ms": premier_son, "total_ms": (time.perf_counter() - t0) * 1000,
                "transcription": transcription, "chrono_serveur_ms": chrono, "sorties": sorties,
                "duree_reponse_audio_s": round(duree_audio, 2)}


async def principal(a) -> None:
    questions = [json.loads(ligne) for ligne in (RACINE / "data/eval/questions_latence.jsonl").read_text().splitlines()]
    tts = Synthetiseur(a.voix)
    audios = {}
    for q in questions:
        morceau, _ = tts.synthetiser(q["texte"], q["langue"])
        signal = reechantillonner(pcm16_vers_float(morceau.pcm16), morceau.taux, 16000)
        audios[q["id"]] = float_vers_pcm16(np.concatenate([np.zeros(3200, np.float32), signal, np.zeros(4800, np.float32)]))
    for q in questions[: a.prechauffage]:
        await une_question(a.url, audios[q["id"]])
    lignes = []
    for q in questions[: a.limite]:
        r = await une_question(a.url, audios[q["id"]])
        tr = r["transcription"] or {}
        lignes.append({"id": q["id"], "langue": q["langue"], "question": q["texte"],
                       "transcription": tr.get("texte"), "langue_detectee": tr.get("langue"),
                       "confiance_stt": tr.get("confiance"),
                       "wer": round(taux_erreur_mots(q["texte"], tr.get("texte") or ""), 3),
                       "premier_son_ms": round(r["premier_son_ms"], 1) if r["premier_son_ms"] else None,
                       "total_ms": round(r["total_ms"], 1), **{f"serveur_{k}_ms": v for k, v in (r["chrono_serveur_ms"] or {}).items()},
                       "duree_reponse_audio_s": r["duree_reponse_audio_s"],
                       "reponse": " ".join(s["texte"] for s in r["sorties"])})
        print(q["id"], lignes[-1]["premier_son_ms"], lignes[-1]["transcription"])
    ps = [x["premier_son_ms"] for x in lignes if x["premier_son_ms"] is not None]

    def resume(cle):
        v = [x[cle] for x in lignes if x.get(cle) is not None]
        return {"p50": round(centile(v, 50), 1), "p95": round(centile(v, 95), 1), "n": len(v)}

    bilan = {
        "mesure": "E1 voix seulement : bouton relâché → premier son de la réponse",
        "etiquette": a.etiquette,
        "date": datetime.now().isoformat(timespec="seconds"),
        "conditions": {
            "questions": "50 questions synthétisées par Piper (voix de synthèse, pas de voix humaine)",
            "reseau": "client et serveur sur la même machine (boucle locale) : sans réseau sans fil",
            "machine": f"{platform.machine()} {platform.system()} {platform.release()}",
            "processeur": a.processeur,
            "stt": a.stt, "llm": a.llm, "tts": "Piper medium (fr_FR-siwis, es_ES-davefx, en_US-lessac)",
            "prechauffage_exclu": a.prechauffage,
        },
        "n": len(lignes),
        "sans_son": len(lignes) - len(ps),
        "premier_son_ms": resume("premier_son_ms"),
        "decoupage_serveur_ms": {k: resume(f"serveur_{k}_ms") for k in ("stt", "premiere_sortie", "premier_audio", "fin")},
        "total_ms": resume("total_ms"),
        "wer_moyen": round(statistics.mean(x["wer"] for x in lignes), 3),
        "langue_correcte": sum(x["langue_detectee"] == x["langue"] for x in lignes),
        "par_langue": {lg: {"n": sum(x["langue"] == lg for x in lignes),
                            "premier_son_p50_ms": round(centile([x["premier_son_ms"] for x in lignes if x["langue"] == lg and x["premier_son_ms"]], 50), 1),
                            "wer_moyen": round(statistics.mean([x["wer"] for x in lignes if x["langue"] == lg] or [float("nan")]), 3)}
                       for lg in ("fr", "es", "en")},
    }
    dest = RACINE / "resultats" / "latence"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"e1_voix_{a.etiquette}.json").write_text(json.dumps({"bilan": bilan, "questions": lignes}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="ws://127.0.0.1:8765/ws")
    p.add_argument("--voix", type=Path, required=True)
    p.add_argument("--etiquette", default="boucle_locale_cpu")
    p.add_argument("--prechauffage", type=int, default=2)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--processeur", default="")
    p.add_argument("--stt", default="faster-whisper small int8 (CPU)")
    p.add_argument("--llm", default="Qwen3-VL 2B Instruct Q4 (Ollama, GPU Apple M4 Pro par Metal)")
    asyncio.run(principal(p.parse_args()))
