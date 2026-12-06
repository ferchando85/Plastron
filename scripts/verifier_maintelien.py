"""Étape 0 : vérifie que le noyau de MainteLien dont Plastron dépend est présent et que ses tests passent.

  python scripts/verifier_maintelien.py --source ../MainteLien   # écrit resultats/etape0_maintelien.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
NOYAU = {
    "registre des machines": "data/machines.yaml",
    "schéma pydantic des fiches": "maintelien/fiches.py",
    "garde-fous de cadenassage": "maintelien/securite.py",
    "recherche BM25": "maintelien/index_bm25.py",
    "tests de sécurité": "tests/test_securite_cadenassage.py",
}
TESTS_NOYAU = ["tests/test_securite_cadenassage.py", "tests/test_fiches_schema.py", "tests/test_machines.py",
               "tests/test_recherche.py", "tests/test_langue.py"]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--python", default=None, help="interpréteur qui a MainteLien et pytest")
    a = p.parse_args()
    src = a.source.resolve()
    python = a.python or str(src / ".venv" / "bin" / "python")
    presents = {nom: (src / chemin).is_file() for nom, chemin in NOYAU.items()}
    fiches = sorted(f.name for f in (src / "data" / "fiches").glob("*.yaml"))
    def pytest(*cibles):
        r = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *cibles], cwd=src,
                           capture_output=True, text=True)
        bilan = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        return r, {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|error|errors|skipped)", bilan)}

    # Le noyau dont Plastron dépend ; le reste de la suite (évaluations, README) est noté à titre indicatif.
    r, nombres = pytest(*TESTS_NOYAU)
    r_tout, nombres_tout = pytest()
    commit = subprocess.run(["git", "-C", str(src), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    sortie = {
        "date": date.today().isoformat(),
        "commit_maintelien": commit,
        "noyau_present": presents,
        "fiches": fiches,
        "tests_noyau": nombres,
        "fichiers_tests_noyau": TESTS_NOYAU,
        "tests_suite_complete": nombres_tout,
        "conforme": all(presents.values()) and len(fiches) >= 2 and r.returncode == 0,
    }
    dest = RACINE / "resultats" / "etape0_maintelien.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(sortie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(sortie, ensure_ascii=False))
    return 0 if sortie["conforme"] else 1


if __name__ == "__main__":
    sys.exit(main())
