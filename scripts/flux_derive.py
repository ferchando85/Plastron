"""Flux Prefect de suivi de dérive (laboratoire local) : lit le journal de référence et le journal courant,
calcule le PSI des statuts d'identification et lève une alerte au-delà du seuil.

  python scripts/flux_derive.py --reference <ref.sqlite> --courant <courant.sqlite> --nom <nom>
Résultat : resultats/mlops/derive_<nom>.json. Code de sortie 2 si alerte.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from prefect import flow, get_run_logger, task

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.mlops.derive import SEUIL_PSI, comparer, lire_identifications  # noqa: E402


@task
def charger(chemin: str) -> list[dict]:
    return lire_identifications(chemin)


@task
def evaluer(reference: list[dict], courant: list[dict], seuil: float) -> dict:
    return comparer(reference, courant, seuil)


@task
def alerter(resultat: dict) -> None:
    log = get_run_logger()
    if resultat["alerte"]:
        log.warning("DÉRIVE : PSI %.3f > %.2f ; « je ne reconnais pas » %.1f %% → %.1f %%", resultat["psi"],
                    resultat["seuil"], 100 * resultat["non_reconnu_reference"], 100 * resultat["non_reconnu_courant"])
    else:
        log.info("pas de dérive : PSI %.3f ≤ %.2f", resultat["psi"], resultat["seuil"])


@flow(name="plastron-derive-identification")
def suivi_derive(reference: str, courant: str, seuil: float = SEUIL_PSI) -> dict:
    resultat = evaluer(charger(reference), charger(courant), seuil)
    alerter(resultat)
    return resultat


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--reference", required=True)
    a.add_argument("--courant", required=True)
    a.add_argument("--nom", required=True)
    a.add_argument("--seuil", type=float, default=SEUIL_PSI)
    args = a.parse_args()
    t0 = time.perf_counter()
    resultat = suivi_derive(args.reference, args.courant, args.seuil)
    resultat |= {"nature": "sessions synthétiques (images générées, voie QR réelle, journal réel)",
                 "date": time.strftime("%Y-%m-%d"), "nom": args.nom, "duree_flux_s": round(time.perf_counter() - t0, 1)}
    dest = RACINE / "resultats" / "mlops"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"derive_{args.nom}.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2))
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 2 if resultat["alerte"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
