"""Mots de commande courts (« oui », « suivant »…) : reconnaissance avec et sans indices, et faux positifs dans
le bruit. Voix de SYNTHÈSE du système (`say`, plusieurs voix par langue), pas de voix humaine : c'est un
substitut en attendant les 150 phrases enregistrées de E6.

Pour chaque mot et chaque voix : transcription dans la langue de la séance, sans indice, avec les indices de
`pipeline.MOTS_COURTS`, et selon la politique du serveur (`pipeline.transcrire_court`). Un mot est « reconnu » si la règle de Plastron le comprend (comprendre.py) ET que la
confiance atteint le seuil de sécurité. Bruit : 40 extraits de 1,5 s (silence et bruit blanc de deux niveaux).

  python scripts/eval_mots_courts.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron import comprendre as C  # noqa: E402
from plastron.config import Config  # noqa: E402
from plastron.pipeline import MOTS_COURTS, transcrire_court  # noqa: E402
from plastron.voix.stt import Reconnaisseur  # noqa: E402

VOIX = {
    "fr": ["Eddy (French (Canada))", "Flo (French (Canada))", "Amélie", "Reed (French (Canada))", "Jacques"],
    "es": ["Eddy (Spanish (Mexico))", "Flo (Spanish (Spain))", "Mónica", "Paulina", "Reed (Spanish (Mexico))"],
    "en": ["Eddy (English (US))", "Flo (English (US))", "Fred", "Reed (English (US))", "Rocko (English (US))"],
}
MOTS = {
    "fr": [("Oui.", "oui"), ("Non.", "non"), ("Suivant.", "suivant"), ("Répète.", "repete")],
    "es": [("Sí.", "oui"), ("No.", "non"), ("Siguiente.", "suivant"), ("Repite.", "repete")],
    "en": [("Yes.", "oui"), ("No.", "non"), ("Next.", "suivant"), ("Repeat.", "repete")],
}


MODES = ("sans", "avec", "politique")  # politique = pipeline.transcrire_court (celle du serveur)


def transcrire(stt, a, lg, mode):
    if mode == "sans":
        return stt.transcrire(a, lg)
    if mode == "avec":
        return stt.transcrire(a, lg, indices=MOTS_COURTS[lg])
    return transcrire_court(stt, a, lg)


def compris(texte: str, attendu: str) -> bool:
    if attendu in ("oui", "non"):
        return C.oui_non(texte) == attendu
    return C.contient(C.SUIVANT if attendu == "suivant" else C.REPETE, texte)


def synthese(texte: str, voix: str, dossier: Path) -> np.ndarray:
    aiff, wav = dossier / "m.aiff", dossier / "m.wav"
    subprocess.run(["say", "-v", voix, "-o", str(aiff), texte], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), "-ar", "16000", "-ac", "1", str(wav)], check=True)
    w = wave.open(str(wav))
    return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def main() -> int:
    config = Config.depuis_environnement()
    stt = Reconnaisseur(config.modele_stt, str(config.dossier_modeles / "whisper"))
    seuil = C.SEUIL_CONFIANCE_SECURITE
    lignes = []
    with tempfile.TemporaryDirectory() as tmp:
        for lg, voix in VOIX.items():
            for v in voix:
                for mot, attendu in MOTS[lg]:
                    a = synthese(mot, v, Path(tmp))
                    for mode in MODES:
                        t = transcrire(stt, a, lg, mode)
                        lignes.append({"langue": lg, "voix": v, "mot": mot, "mode": mode, "texte": t.texte,
                                       "confiance": round(t.confiance, 3),
                                       "reconnu": compris(t.texte, attendu) and t.confiance >= seuil})
    rng = np.random.default_rng(2026)
    bruit = []
    for i in range(40):
        a = np.zeros(24000, np.float32) if i % 4 == 0 else rng.normal(0, [0.01, 0.03, 0.1][i % 3], 24000).astype(np.float32)
        for lg in VOIX:
            for mode in MODES:
                t = transcrire(stt, a, lg, mode)
                commande = any(compris(t.texte, x) for x in ("oui", "non", "suivant", "repete"))
                bruit.append({"langue": lg, "mode": mode, "texte": t.texte, "confiance": round(t.confiance, 3),
                              "commande_lue": commande, "commande_acceptee": commande and t.confiance >= seuil})

    def taux(sel):
        return {"n": len(sel), "reconnus": sum(x["reconnu"] for x in sel)}

    resume = {
        "nature": "voix de synthèse du système (say), 5 voix par langue, 4 mots ; bruit et silence générés ; "
                  "aucune voix humaine",
        "date": time.strftime("%Y-%m-%d"), "stt": f"faster-whisper {config.modele_stt} int8 (processeur)",
        "seuil_confiance": seuil,
        "mots": {mode: {"total": taux([x for x in lignes if x["mode"] == mode]),
                        **{lg: taux([x for x in lignes if x["mode"] == mode and x["langue"] == lg]) for lg in VOIX}}
                 for mode in MODES},
        "bruit": {mode: {"n": sum(x["mode"] == mode for x in bruit),
                         "commande_lue": sum(x["mode"] == mode and x["commande_lue"] for x in bruit),
                         "commande_acceptee": sum(x["mode"] == mode and x["commande_acceptee"] for x in bruit),
                         "confiance_max_commande_lue": max([x["confiance"] for x in bruit
                                                            if x["mode"] == mode and x["commande_lue"]], default=None)}
                  for mode in MODES},
    }
    dest = RACINE / "resultats" / "voix"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "mots_courts.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
    (dest / "mots_courts_detail.json").write_text(json.dumps({"mots": lignes, "bruit": bruit}, ensure_ascii=False, indent=1))
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
