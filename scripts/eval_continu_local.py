"""Mode continu sur le serveur local (Mac mini M4 Pro) : E8 (débit montant) et faisabilité d'une image par seconde.

Échantillon : images d'un enregistrement de test d'IndustReal (Apache 2.0), lues à distance dans l'archive de
4TU.ResearchData (une image par seconde), gardées hors du dépôt.

Mesures :
- E8 : taille des images telles que le client les envoie (640 px de large, JPEG qualité 80) → kbit/s à 1 et
  0,5 image/s. Encodeur JPEG de PIL, pas celui du navigateur : ordre de grandeur, à recouper sur téléphone ;
- latence de la vérification d'étape par le VLM local (Qwen3-VL 2B, Ollama sur le GPU intégré, Metal) ;
- part des images analysées avec la règle du serveur (une analyse à la fois, les autres images ignorées),
  calculée sur la ligne de temps à partir des latences mesurées.

  python scripts/eval_continu_local.py --echantillon <dossier hors dépôt> [--n 60]
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import statistics
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.config import Config  # noqa: E402
from plastron.continu import VerificateurEtape  # noqa: E402
from plastron.llm import ClientLLM  # noqa: E402

ENREGISTREMENT = "03_assy_0_1"


def telecharger(dest: Path, n: int) -> list[Path]:
    spec = importlib.util.spec_from_file_location("noyau", RACINE / "kaggle" / "e4_industreal" / "noyau.py")
    noyau = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(noyau)
    noyau.journal = lambda *m: print(*m)
    dest.mkdir(parents=True, exist_ok=True)
    deja = sorted(dest.glob("*.jpg"))
    if len(deja) >= n:
        return deja[:n]
    z = zipfile.ZipFile(io.BufferedReader(noyau.FichierDistant(noyau.ARCHIVES_TEST["test_p1.zip"]), buffer_size=1 << 20))
    images = sorted(x for x in z.namelist() if x.startswith(f"{ENREGISTREMENT}/rgb/") and x.endswith(".jpg"))
    for chemin in images[::10][:n]:
        (dest / chemin.rsplit("/", 1)[1]).write_bytes(z.read(chemin))
    return sorted(dest.glob("*.jpg"))[:n]


def jpeg_client(p: Path) -> bytes:
    img = Image.open(p).convert("RGB")
    img = img.resize((640, round(640 * img.height / img.width)))
    t = io.BytesIO()
    img.save(t, "JPEG", quality=80)
    return t.getvalue()


def part_analysee(latences: list[float], periode: float = 1.0) -> float:
    """Images arrivant toutes les `periode` s ; une image n'est analysée que si l'analyse précédente est finie."""
    libre_a, analysees, i = 0.0, 0, 0
    for k in range(len(latences) * 10):
        t = k * periode
        if t >= libre_a:
            libre_a = t + latences[i % len(latences)]
            analysees += 1
            i += 1
        if i >= len(latences):
            return analysees / (k + 1)
    return analysees / (len(latences) * 10)


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--echantillon", type=Path, required=True)
    a.add_argument("--n", type=int, default=60)
    args = a.parse_args()
    fichiers = telecharger(args.echantillon, args.n)
    jpegs = [jpeg_client(f) for f in fichiers]
    tailles = [len(j) for j in jpegs]
    config = Config.depuis_environnement()
    verif = VerificateurEtape(ClientLLM(modele=config.modele_llm))
    latences, reponses = [], []
    for j in jpegs:
        v = verif.verifier(j, "le châssis avant de la voiture jouet est installé")
        latences.append(v.duree_s)
        reponses.append(v.reponse)
    res = {
        "nature": f"images réelles IndustReal ({ENREGISTREMENT}, une par seconde), serveur local Mac mini M4 Pro, "
                  "(VLM par Ollama sur le GPU intégré, Metal) ; aucune mesure en 4G",
        "date": time.strftime("%Y-%m-%d"), "n_images": len(jpegs), "modele_vlm": config.modele_llm,
        "e8": {"image": "640 px de large, JPEG qualité 80 (PIL)", "octets_moyen": round(statistics.mean(tailles)),
               "octets_p95": int(np.percentile(tailles, 95)),
               "kbit_s_a_1_img_s": round(statistics.mean(tailles) * 8 / 1000, 1),
               "kbit_s_a_0_5_img_s": round(statistics.mean(tailles) * 4 / 1000, 1)},
        "verification_vlm_s": {"p50": round(statistics.median(latences), 2),
                               "p95": round(float(np.percentile(latences, 95)), 2)},
        "part_images_analysees_a_1_img_s": round(part_analysee(latences), 3),
        "reponses": {r: reponses.count(r) for r in ("oui", "non", "incertain")},
    }
    sortie = RACINE / "resultats" / "continu"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "e8_et_latence_locale.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
