"""Sessions SYNTHÉTIQUES pour le suivi de dérive : la vraie session et la vraie cascade d'identification (voie QR,
sans modèle de langue) traitent des images générées, et le journal SQLite enregistre chaque identification.

Deux conditions : « normale » (étiquette de 15 à 36 % de la largeur de l'image, comme quand le technicien est
près de l'équipement) et « eloignee » (6 à 15 %, technicien plus loin : dérive simulée).

  python scripts/sessions_synthetiques.py --condition normale --n 200 --graine 1 --journal <fichier.sqlite>
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(RACINE / "scripts"))

from eval_identification import deformer, en_jpeg, etiquette_qr, fond  # noqa: E402
from plastron.journal import Journal  # noqa: E402
from plastron.outils.identification import IdentifieurCascade  # noqa: E402
from plastron.session import Session  # noqa: E402
from plastron.voix.stt import Transcription  # noqa: E402

CONDITIONS = {"normale": (0.15, 0.36), "eloignee": (0.06, 0.15)}


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--condition", choices=sorted(CONDITIONS), required=True)
    a.add_argument("--n", type=int, default=200)
    a.add_argument("--graine", type=int, default=1)
    a.add_argument("--journal", type=Path, required=True)
    args = a.parse_args()
    r = random.Random(args.graine)
    ident = IdentifieurCascade(llm=None)
    journal = Journal(args.journal)
    machines = sorted(ident.connus)
    bas, haut = CONDITIONS[args.condition]
    for _ in range(args.n):
        m = r.choice(machines)
        toile, meta = deformer(r, etiquette_qr(f"PLASTRON:{m}", m), fond(r), r.uniform(bas, haut))
        session = Session(identifieur=ident, journal=journal, registre=ident.registre)
        list(session.traiter(Transcription("Je dois remplacer le filtre.", "fr", 1.0, 0.95, 1.0, 0.0),
                             [en_jpeg(toile, meta.get("jpeg", 75))]))
    print(f"{args.n} sessions synthétiques ({args.condition}) écrites dans le journal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
