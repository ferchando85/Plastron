"""Recopie le paquet MainteLien dans tiers/maintelien/ et note sa provenance.

Plastron réutilise MainteLien (fiches littérales, registre des machines, garde-fous, BM25)
au lieu de le réécrire. Le dépôt MainteLien est privé : pour que l'intégration continue
puisse l'installer sans jeton, on en garde une copie exacte du code (et les fiches de cadenassage, sans autres données) dans
tiers/maintelien/, avec l'empreinte SHA-256 de chaque fichier et le commit d'origine.

  python scripts/synchroniser_maintelien.py --source ../MainteLien     # recopie
  python scripts/synchroniser_maintelien.py --verifier                 # la copie est-elle intacte ?
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CIBLE = RACINE / "tiers" / "maintelien"
PROVENANCE = CIBLE / "PROVENANCE.json"


def empreinte(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def fichiers_copies(dossier: Path) -> list[Path]:
    """Le code du paquet, plus les fiches et le registre des machines, recopiés tels quels (octet par octet)."""
    code = [p for p in (dossier / "maintelien").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    donnees = [*(dossier / "data" / "fiches").glob("*.yaml"), dossier / "data" / "machines.yaml"]
    return sorted(p for p in code + donnees if p.is_file())


def recopier(source: Path) -> dict:
    if CIBLE.exists():
        shutil.rmtree(CIBLE)
    (CIBLE / "maintelien").mkdir(parents=True)
    for f in fichiers_copies(source):
        dest = CIBLE / f.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
    shutil.copy2(source / "pyproject.toml", CIBLE / "pyproject.toml")
    shutil.copy2(source / "LICENSE", CIBLE / "LICENSE")
    shutil.copy2(source / "README.md", CIBLE / "README.md")
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True, check=True).stdout.strip()
    provenance = {
        "projet": "MainteLien",
        "commit": commit,
        "fichiers": {str(f.relative_to(CIBLE)): empreinte(f) for f in fichiers_copies(CIBLE)},
    }
    PROVENANCE.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return provenance


def verifier() -> list[str]:
    provenance = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    ecarts = []
    attendus = provenance["fichiers"]
    presents = {str(f.relative_to(CIBLE)) for f in fichiers_copies(CIBLE)}
    for nom in sorted(presents - set(attendus)):
        ecarts.append(f"fichier en trop : {nom}")
    for nom, h in attendus.items():
        chemin = CIBLE / nom
        if not chemin.is_file():
            ecarts.append(f"fichier manquant : {nom}")
        elif empreinte(chemin) != h:
            ecarts.append(f"fichier modifié : {nom}")
    return ecarts


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", type=Path)
    p.add_argument("--verifier", action="store_true")
    a = p.parse_args()
    if a.verifier:
        ecarts = verifier()
        for e in ecarts:
            print(e)
        return 1 if ecarts else 0
    if not a.source:
        p.error("--source ou --verifier")
    prov = recopier(a.source.resolve())
    print(f"MainteLien {prov['commit']} : {len(prov['fichiers'])} fichiers recopiés")
    return 0


if __name__ == "__main__":
    sys.exit(main())
