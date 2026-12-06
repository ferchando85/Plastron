"""Registre de modèles MLflow local pour la configuration d'identification, avec porte de qualité et retour
arrière (laboratoire local, pas de production).

Une « version » de l'identification est sa configuration (encodeur, seuils, largeur de lecture QR, empreinte du
registre des équipements) accompagnée de ses résultats E2 enregistrés. L'alias « production » désigne la version
en service ; l'historique des promotions est gardé dans une étiquette du modèle enregistré.

  python scripts/mlops.py evaluations             # chaque résultat de resultats/ devient une exécution MLflow
  python scripts/mlops.py proposer --e2 resultats/identification/e2_synthetique_qr_reference.json
  python scripts/mlops.py proposer --e2 resultats/identification/e2_synthetique_qr320.json --largeur-qr 320
  python scripts/mlops.py forcer --version 2      # déploiement fautif volontaire (pour tester le retour arrière)
  python scripts/mlops.py retour-arriere          # une seule commande : revient à la version précédente
  python scripts/mlops.py etat
  python scripts/mlops.py demo                    # tout le scénario ci-dessus, résultat dans resultats/mlops/

Emplacement : variables MLFLOW_TRACKING_URI (par défaut sqlite:///mlflow.db) et PLASTRON_MLFLOW_ARTEFACTS
(dossier des artefacts ; par défaut ./mlruns). Les deux sont ignorés par git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import mlflow
from mlflow import MlflowClient

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.mlops.porte import decider  # noqa: E402
from plastron.outils.identification import Seuils  # noqa: E402

MODELE = "plastron-identification"
ALIAS = "production"
E3 = RACINE / "resultats" / "securite" / "e3.json"


def experience(nom: str) -> None:
    """Crée l'expérience avec ses artefacts hors du dépôt si demandé, puis la rend active."""
    if mlflow.get_experiment_by_name(nom) is None:
        artefacts = Path(os.environ.get("PLASTRON_MLFLOW_ARTEFACTS", RACINE / "mlruns")).resolve()
        mlflow.create_experiment(nom, artifact_location=artefacts.as_uri() + f"/{nom}")
    mlflow.set_experiment(nom)


def client() -> MlflowClient:
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{RACINE / 'mlflow.db'}"))
    c = MlflowClient()
    try:
        c.get_registered_model(MODELE)
    except Exception:
        c.create_registered_model(MODELE, description="Configuration de la cascade d'identification de Plastron")
    return c


def historique(c: MlflowClient) -> list[str]:
    return json.loads(c.get_registered_model(MODELE).tags.get("historique_production", "[]"))


def production(c: MlflowClient):
    try:
        return c.get_model_version_by_alias(MODELE, ALIAS)
    except Exception:
        return None


def mettre_en_production(c: MlflowClient, version: str, motif: str) -> None:
    h = historique(c) + [version]
    c.set_registered_model_alias(MODELE, ALIAS, version)
    c.set_registered_model_tag(MODELE, "historique_production", json.dumps(h))
    c.set_model_version_tag(MODELE, version, "derniere_promotion", f"{time.strftime('%Y-%m-%d %H:%M:%S')} ({motif})")


def e2_de(c: MlflowClient, version) -> dict:
    chemin = c.download_artifacts(version.run_id, "e2.json", tempfile.mkdtemp())
    return json.loads(Path(chemin).read_text())


def proposer(c: MlflowClient, e2_chemin: Path, largeur_qr: int | None) -> dict:
    e2 = json.loads(e2_chemin.read_text())
    registre = RACINE / "tiers" / "maintelien" / "data" / "machines.yaml"
    config = {"seuils": {**Seuils(largeur_qr=largeur_qr).__dict__},
              "encodeur": "dinov2_small", "registre_sha256": hashlib.sha256(registre.read_bytes()).hexdigest()[:16]
              if registre.is_file() else None, "resultats": str(e2_chemin.relative_to(RACINE))}
    experience("plastron-identification")
    with mlflow.start_run(run_name=f"identification largeur_qr={largeur_qr}") as run:
        mlflow.log_params({"largeur_qr": largeur_qr, "visuel_min": config["seuils"]["visuel_min"],
                           "visuel_marge": config["seuils"]["visuel_marge"], "nature_e2": e2["nature"][:200]})
        q = e2["qr"]
        mlflow.log_metrics({"e2_qr_lecture": q["lecture_correcte"], "e2_qr_abstention_inconnus": q["abstention_negatifs"],
                            "e2_qr_mauvaise_machine": q["mauvais_equipement"], "e2_qr_ms_p50": q["ms_p50"]})
        mlflow.log_dict(config, "configuration.json")
        mlflow.log_dict(e2, "e2.json")
        version = c.create_model_version(MODELE, f"{run.info.artifact_uri}", run.info.run_id)
    prod = production(c)
    decision = decider(e2, e2_de(c, prod) if prod else None, json.loads(E3.read_text()))
    c.set_model_version_tag(MODELE, version.version, "porte", "acceptee" if decision.acceptee else "refusee")
    c.set_model_version_tag(MODELE, version.version, "porte_detail", json.dumps(decision.resume(), ensure_ascii=False))
    if decision.acceptee:
        mettre_en_production(c, version.version, "porte de qualité acceptée")
    return {"version": version.version, "largeur_qr": largeur_qr, "comparee_a": prod.version if prod else None,
            **decision.resume(), "production_apres": production(c).version if production(c) else None}


def retour_arriere(c: MlflowClient) -> dict:
    h = historique(c)
    if len(h) < 2:
        raise SystemExit("aucune version précédente en production")
    avant, cible = h[-1], h[-2]
    mettre_en_production(c, cible, f"retour arrière depuis la version {avant}")
    return {"depuis": avant, "vers": cible, "production_apres": production(c).version}


def evaluations() -> int:
    """Chaque fichier de résultats devient une exécution MLflow (paramètres et métriques numériques à plat)."""
    experience("plastron-evaluations")
    n = 0
    for f in sorted((RACINE / "resultats").rglob("*.json")):
        if "detail" in f.name or "predictions" in f.name:
            continue
        donnees = json.loads(f.read_text())
        if not isinstance(donnees, dict):
            continue
        metriques: dict[str, float] = {}

        def aplatir(d, prefixe="", metriques=metriques):
            for k, v in d.items():
                cle = f"{prefixe}{k}"
                if isinstance(v, bool):
                    metriques[cle] = float(v)
                elif isinstance(v, (int, float)):
                    metriques[cle] = float(v)
                elif isinstance(v, dict):
                    aplatir(v, cle + ".", metriques)

        aplatir(donnees)
        metriques = {"".join(ch if ch.isalnum() or ch in "._-/ " else "_" for ch in k)[:250]: v
                     for k, v in metriques.items()}
        with mlflow.start_run(run_name=str(f.relative_to(RACINE / "resultats"))):
            mlflow.log_param("fichier", str(f.relative_to(RACINE)))
            if metriques:
                mlflow.log_metrics(metriques)
            mlflow.log_artifact(str(f))
        n += 1
    return n


def main() -> int:
    a = argparse.ArgumentParser()
    sous = a.add_subparsers(dest="commande", required=True)
    p = sous.add_parser("proposer")
    p.add_argument("--e2", type=Path, required=True)
    p.add_argument("--largeur-qr", type=int, default=None)
    f = sous.add_parser("forcer")
    f.add_argument("--version", required=True)
    for nom in ("retour-arriere", "etat", "evaluations", "demo"):
        sous.add_parser(nom)
    args = a.parse_args()
    c = client()
    if args.commande == "proposer":
        print(json.dumps(proposer(c, args.e2.resolve(), args.largeur_qr), ensure_ascii=False, indent=2))
    elif args.commande == "forcer":
        mettre_en_production(c, args.version, "forcée à la main, sans la porte de qualité")
        print(f"production = version {production(c).version} (forcée)")
    elif args.commande == "retour-arriere":
        print(json.dumps(retour_arriere(c), ensure_ascii=False))
    elif args.commande == "etat":
        prod = production(c)
        print(json.dumps({"production": prod.version if prod else None, "historique": historique(c)}))
    elif args.commande == "evaluations":
        print(f"{evaluations()} fichiers de résultats enregistrés")
    elif args.commande == "demo":
        ident = RACINE / "resultats" / "identification"
        t = time.perf_counter()
        etapes = {"v_reference": proposer(c, ident / "e2_synthetique_qr_reference.json", None),
                  "v_candidate_qr320": proposer(c, ident / "e2_synthetique_qr320.json", 320)}
        mauvaise = etapes["v_candidate_qr320"]["version"]
        mettre_en_production(c, mauvaise, "forcée à la main, sans la porte de qualité (essai de retour arrière)")
        etapes["forcage"] = {"production_apres": production(c).version}
        t_rb = time.perf_counter()
        etapes["retour_arriere"] = retour_arriere(c) | {"duree_s": round(time.perf_counter() - t_rb, 2)}
        resume = {"nature": "laboratoire local : registre MLflow local (SQLite), résultats E2 synthétiques",
                  "date": time.strftime("%Y-%m-%d"), "mlflow": mlflow.__version__, "etapes": etapes,
                  "retour_arriere_reussi": etapes["retour_arriere"]["vers"] == etapes["v_reference"]["version"]
                  and production(c).version == etapes["v_reference"]["version"],
                  "duree_totale_s": round(time.perf_counter() - t, 1)}
        dest = RACINE / "resultats" / "mlops"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "registre_demo.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
        print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
