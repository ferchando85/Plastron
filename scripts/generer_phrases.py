"""Génère avec Piper les phrases de sécurité préenregistrées du client (jouées sans réseau, règle 16).

  python scripts/generer_phrases.py --voix <dossier des voix Piper>
"""
from __future__ import annotations

import argparse
from pathlib import Path

from plastron.voix.audio import ecrire_wav
from plastron.voix.tts import Synthetiseur

RACINE = Path(__file__).resolve().parents[1]
PHRASES = {
    "connexion_perdue": {
        "fr": "Connexion perdue. Ne poursuivez pas sans la procédure.",
        "es": "Conexión perdida. No continúe sin el procedimiento.",
        "en": "Connection lost. Do not continue without the procedure.",
    },
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voix", type=Path, required=True)
    a = p.parse_args()
    tts = Synthetiseur(a.voix)
    dest = RACINE / "clients" / "web" / "phrases"
    dest.mkdir(parents=True, exist_ok=True)
    for nom, langues in PHRASES.items():
        for langue, texte in langues.items():
            morceau, _ = tts.synthetiser(texte, langue)
            (dest / f"{nom}_{langue}.wav").write_bytes(ecrire_wav(morceau.pcm16, morceau.taux))
            print(nom, langue)


if __name__ == "__main__":
    main()
