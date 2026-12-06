"""Prépare un noyau ou un jeu de données Kaggle dans kaggle/_genere/ (ignoré par git).

L'utilisateur Kaggle est lu au moment de l'exécution (variable KAGGLE_USERNAME ou fichier de
configuration de la CLI officielle) et n'est jamais écrit dans le dépôt. Les modèles de
métadonnées (`*.modele.json`) contiennent `{utilisateur}` à la place.

  python scripts/kaggle_metadonnees.py noyau export_onnx
  python scripts/kaggle_metadonnees.py donnees identification_d3 --source <dossier des fichiers>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
GENERE = RACINE / "kaggle" / "_genere"


def utilisateur() -> str:
    if os.environ.get("KAGGLE_USERNAME"):
        return os.environ["KAGGLE_USERNAME"]
    config = Path.home() / ".kaggle" / "kaggle.json"
    return json.loads(config.read_text())["username"]


def remplir(modele: Path, dest: Path, extra: dict | None = None) -> dict:
    texte = modele.read_text(encoding="utf-8").replace("{utilisateur}", utilisateur())
    meta = json.loads(texte)
    meta.update(extra or {})
    for cle in ("dataset_sources", "kernel_sources"):
        meta[cle] = [s.replace("{utilisateur}", utilisateur()) for s in meta.get(cle, [])]
    dest.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if not meta.get("is_private", True) or meta.get("isPrivate") is False:
        raise SystemExit("refus : tout noyau ou jeu de données Plastron doit être privé")
    return meta


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("genre", choices=["noyau", "donnees"])
    p.add_argument("nom")
    p.add_argument("--source", type=Path, help="dossier des fichiers du jeu de données")
    a = p.parse_args()
    src = RACINE / "kaggle" / a.nom
    dest = GENERE / a.nom
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if a.genre == "noyau":
        for f in src.iterdir():
            if f.name != "kernel-metadata.modele.json" and f.is_file():
                shutil.copy2(f, dest / f.name)
        meta = remplir(src / "kernel-metadata.modele.json", dest / "kernel-metadata.json")
    else:
        for f in (a.source or src).iterdir():
            if f.is_file() and not f.name.endswith(".modele.json"):
                shutil.copy2(f, dest / f.name)
        meta = remplir(src / "dataset-metadata.modele.json", dest / "dataset-metadata.json")
    print(f"prêt : {dest.relative_to(RACINE)} (privé : {meta.get('is_private', meta.get('isPrivate'))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
