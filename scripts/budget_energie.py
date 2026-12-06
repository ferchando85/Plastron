"""Budget énergétique ESTIMÉ de la broche (aucune mesure : la carte n'est pas achetée).

Entrées : courants publiés par le fabricant de la carte (diffusion caméra ≈ 155 mA en moyenne à 3,8 V ;
Wi-Fi actif ≈ 110 mA) et hypothèses écrites ci-dessous. Autonomie = capacité / courant moyen, sans marge.
Ces chiffres seront remplacés par la mesure E5 (wattmètre USB) quand la carte existera.

  python scripts/budget_energie.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CONTINU_MA = 155.0          # publié : diffusion caméra, moyenne
ACTIF_MA = 110.0            # publié : Wi-Fi actif
VEILLE_MA = (5.0, 30.0)     # hypothèse : sommeil léger, Wi-Fi associé, caméra éteinte (selon réglages)
QUESTIONS_H, DUREE_QUESTION_S = 20, 10.0  # hypothèse : mode à la demande
CAPACITES_MAH = (500, 1000)


def demande(veille: float) -> float:
    actif = QUESTIONS_H * DUREE_QUESTION_S / 3600
    return actif * CONTINU_MA + (1 - actif) * veille


def main() -> int:
    modes = {
        "veille": VEILLE_MA,
        "a_la_demande_20_questions_h": tuple(round(demande(v), 1) for v in VEILLE_MA),
        "continu_1_image_s": (CONTINU_MA, CONTINU_MA),
    }
    lignes = []
    for mode, (bas, haut) in modes.items():
        ligne = {"mode": mode, "courant_ma_min": bas, "courant_ma_max": haut}
        for cap in CAPACITES_MAH:
            ligne[f"autonomie_h_{cap}mah_min"] = round(cap / haut, 1)
            ligne[f"autonomie_h_{cap}mah_max"] = round(cap / bas, 1)
        lignes.append(ligne)
    dest = RACINE / "resultats" / "broche"
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "budget_energie_estime.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    resume = {"nature": "ESTIMATION à partir de courants publiés et d'hypothèses, pas une mesure",
              "hypotheses": {"continu_ma": CONTINU_MA, "wifi_actif_ma": ACTIF_MA, "veille_ma": VEILLE_MA,
                             "questions_par_heure": QUESTIONS_H, "duree_question_s": DUREE_QUESTION_S},
              "modes": lignes}
    (dest / "budget_energie_estime.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
