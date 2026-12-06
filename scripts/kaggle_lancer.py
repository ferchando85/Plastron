"""Lance un noyau Kaggle privé avec la CLI officielle, attend la fin et rapatrie les sorties.

  python scripts/kaggle_lancer.py export_onnx [--gpu]

Une seule exécution GPU à la fois : avant de lancer un noyau GPU, le script vérifie qu'aucun
autre noyau du compte n'est en cours. L'attente suit des intervalles croissants (1, 2, 4, 8 min…).
Les sorties vont dans resultats/kaggle/<nom>/ ; les gros fichiers (poids) restent hors de git.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "scripts"))
from kaggle_metadonnees import utilisateur  # noqa: E402


def kaggle(*args: str, verifier: bool = True) -> str:
    r = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    if verifier and r.returncode != 0:
        raise RuntimeError(f"kaggle {args[0]} {args[1]} : échec ({r.stderr.strip()[-300:]})")
    return r.stdout


def statut(ref: str) -> str:
    sortie = kaggle("kernels", "status", ref, verifier=False).lower()
    for mot in ("complete", "error", "cancel", "running", "queued"):
        if mot in sortie:
            return mot
    return "inconnu"


def noyaux_en_cours() -> list[str]:
    lignes = kaggle("kernels", "list", "--mine", "--page-size", "20", "--csv").splitlines()[1:]
    refs = [ligne.split(",")[0] for ligne in lignes if ligne]
    return [r for r in refs if statut(r) in ("running", "queued")]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("nom")
    p.add_argument("--attente-max-min", type=float, default=240)
    p.add_argument("--sans-pousser", action="store_true", help="seulement attendre et rapatrier")
    a = p.parse_args()
    if not a.sans_pousser:  # toujours repartir des sources à jour de kaggle/<nom>/
        subprocess.run([sys.executable, str(RACINE / "scripts" / "kaggle_metadonnees.py"), "noyau", a.nom], check=True)
    dossier = RACINE / "kaggle" / "_genere" / a.nom
    meta = json.loads((dossier / "kernel-metadata.json").read_text())
    ref = meta["id"]
    if not meta.get("is_private"):
        raise SystemExit("refus : noyau non privé")
    if not a.sans_pousser:
        if meta.get("enable_gpu"):
            en_cours = noyaux_en_cours()
            if en_cours:
                raise SystemExit(f"un autre noyau est en cours ({len(en_cours)}) : une seule exécution GPU à la fois")
        kaggle("kernels", "push", "-p", str(dossier))
        print("poussé ; attente…", flush=True)
    debut, attente = time.time(), 60
    while True:
        time.sleep(attente)
        s = statut(ref)
        print(f"{(time.time() - debut) / 60:.0f} min : {s}", flush=True)
        if s in ("complete", "error", "cancel"):
            break
        if time.time() - debut > a.attente_max_min * 60:
            raise SystemExit("attente maximale dépassée")
        attente = min(attente * 2, 480)
    dest = RACINE / "resultats" / "kaggle" / a.nom
    dest.mkdir(parents=True, exist_ok=True)
    kaggle("kernels", "output", ref, "-p", str(dest), "-o")
    utilisateur()  # la référence complète n'est jamais écrite dans le dépôt
    print(f"statut final : {s} ; sorties dans {dest.relative_to(RACINE)}")
    return 0 if s == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
