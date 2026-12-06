"""Porte de qualité sur des résultats enregistrés (utilisée par l'intégration continue).

  python scripts/porte_qualite.py --candidat resultats/identification/e2_synthetique.json \\
      --reference resultats/identification/e2_synthetique_qr_reference.json
Code de sortie 0 si la version candidate passe, 1 sinon.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.mlops.porte import decider  # noqa: E402


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--candidat", type=Path, required=True)
    a.add_argument("--reference", type=Path, default=None)
    a.add_argument("--e3", type=Path, default=RACINE / "resultats" / "securite" / "e3.json")
    args = a.parse_args()
    lire = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
    d = decider(lire(args.candidat), lire(args.reference) if args.reference else None, lire(args.e3))
    print(json.dumps(d.resume(), ensure_ascii=False, indent=2))
    return 0 if d.acceptee else 1


if __name__ == "__main__":
    raise SystemExit(main())
