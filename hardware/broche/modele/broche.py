"""Modèle 3D CONCEPTUEL de la broche Plastron (phase 1), paramétrique, avec build123d.

Rien n'a été fabriqué ni imprimé. Les cotes des composants viennent des fiches techniques publiques et sont à
recontrôler sur les pièces réelles avant d'imprimer :
- XIAO ESP32-S3 Sense : carte 21 × 17,8 mm ; avec la carte d'extension caméra et micro, enveloppe estimée ici à
  14 mm de haut (à mesurer) ; connecteur USB-C sur un petit côté.
- Batterie LiPo 503035 (500 mAh) : 35 × 30 × 5 mm, plus 3 mm pour le circuit de protection.
- Aimants néodyme 10 × 3 mm : 4 dans le couvercle, 4 dans la plaque portée sous le vêtement.

Pièces exportées (STEP et STL) dans `hardware/broche/modele/sortie/` :
- boitier : coque avant (fenêtre de l'objectif, conduit de la DEL, trou du micro, zone tactile gravée, USB-C) ;
- couvercle : fond vissé, quatre logements d'aimants ;
- plaque : plaque arrière, sous le vêtement, quatre logements d'aimants ;
- composants (pour les rendus seulement) : cartes, caméra, batterie, aimants, pastille tactile.

  python hardware/broche/modele/broche.py      # demande build123d (pip install build123d)
"""
from __future__ import annotations

import json
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    Cylinder,
    Location,
    Pos,
    RectangleRounded,
    Sketch,
    export_step,
    export_stl,
    extrude,
    fillet,
)

SORTIE = Path(__file__).resolve().parent / "sortie"

# ---- cotes (mm) ----
PAROI = 1.6
EXT_L, EXT_P = 44.0, 40.0          # largeur (x) et hauteur (y) extérieures de la face avant
H_BOITIER = 23.0                    # profondeur de la coque avant (z), couvercle non compris
H_COUVERCLE = 4.0
RAYON_COIN = 8.0
CARTE = (17.8, 21.0, 14.0)          # XIAO ESP32-S3 + Sense (x, y, z), USB-C côté -y
BATTERIE = (38.0, 30.0, 5.0)        # 503035 + protection, posée en long
AIMANT_D, AIMANT_H = 10.0, 3.0
POS_AIMANTS = [(-13.0, -11.0), (13.0, -11.0), (-13.0, 11.0), (13.0, 11.0)]
OBJECTIF = (0.0, 6.0, 7.0)          # x, y, diamètre de la fenêtre
DEL = (12.0, 12.5, 2.2)
MICRO = (-12.0, 12.5, 1.2)
TOUCHE = (0.0, -9.0, 15.0)          # x, y, diamètre de la zone tactile gravée


def plaque_arrondie(larg, p, h, r):
    return extrude(Sketch() + RectangleRounded(larg, p, r), amount=h)


def boitier():
    """Coque avant : ouverte du côté du couvercle (z = 0), face avant à z = H_BOITIER."""
    plein = plaque_arrondie(EXT_L, EXT_P, H_BOITIER, RAYON_COIN)
    plein = fillet(plein.edges().group_by(Axis.Z)[-1], radius=3.0)              # arêtes de la face avant
    creux = Pos(0, 0, -0.01) * plaque_arrondie(EXT_L - 2 * PAROI, EXT_P - 2 * PAROI, H_BOITIER - PAROI + 0.01,
                                               RAYON_COIN - PAROI)
    c = plein - creux
    haut = H_BOITIER
    c -= Pos(OBJECTIF[0], OBJECTIF[1], haut - PAROI - 1) * Cylinder(OBJECTIF[2] / 2, PAROI + 2,
                                                                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    c -= Pos(DEL[0], DEL[1], haut - PAROI - 1) * Cylinder(DEL[2] / 2, PAROI + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    c -= Pos(MICRO[0], MICRO[1], haut - PAROI - 1) * Cylinder(MICRO[2] / 2, PAROI + 2,
                                                               align=(Align.CENTER, Align.CENTER, Align.MIN))
    # zone tactile : anneau gravé de 0,4 mm, la pastille de cuivre est collée derrière la paroi
    anneau = Cylinder(TOUCHE[2] / 2, 0.4, align=(Align.CENTER, Align.CENTER, Align.MAX)) - \
        Cylinder(TOUCHE[2] / 2 - 1.0, 0.4, align=(Align.CENTER, Align.CENTER, Align.MAX))
    c -= Pos(TOUCHE[0], TOUCHE[1], haut + 0.001) * anneau
    # USB-C au bord inférieur (-y), à la hauteur de la carte
    z_usb = H_COUVERCLE * 0 + PAROI + BATTERIE[2] + 1.0 + 2.0
    c -= Pos(0, -EXT_P / 2, z_usb) * Box(10.0, 2 * PAROI + 2, 4.0)
    return c


def couvercle():
    c = plaque_arrondie(EXT_L, EXT_P, H_COUVERCLE, RAYON_COIN)
    c = fillet(c.edges().group_by(Axis.Z)[0], radius=1.5)
    for x, y in POS_AIMANTS:                                   # logements ouverts vers l'intérieur
        c -= Pos(x, y, H_COUVERCLE - AIMANT_H) * Cylinder(AIMANT_D / 2 + 0.15, AIMANT_H + 0.01,
                                                           align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Pos(0, 0, -H_COUVERCLE) * c


def plaque():
    p = plaque_arrondie(EXT_L - 2, EXT_P - 2, 4.0, RAYON_COIN - 1)
    p = fillet(p.edges().group_by(Axis.Z)[0], radius=1.5)
    for x, y in POS_AIMANTS:
        p -= Pos(x, y, 4.0 - AIMANT_H) * Cylinder(AIMANT_D / 2 + 0.15, AIMANT_H + 0.01,
                                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    return p


def composants():
    z = 0.0
    bat = Pos(0, 0, z + 0.5) * Box(*BATTERIE, align=(Align.CENTER, Align.CENTER, Align.MIN))
    z_carte = z + 0.5 + BATTERIE[2] + 1.0
    carte = Pos(0, -1.0, z_carte) * Box(CARTE[0], CARTE[1], 1.2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    z_sense = z_carte + 7.0                      # carte d'extension Sense, sur connecteurs
    sense = Pos(0, -1.0, z_sense) * Box(CARTE[0], CARTE[1], 1.2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    blindage = Pos(0, -2.5, z_carte + 1.2) * Box(12.0, 12.0, 2.4, align=(Align.CENTER, Align.CENTER, Align.MIN))
    h_cam = H_BOITIER - PAROI - (z_sense + 1.2) - 0.3   # module caméra sur la carte Sense, jusqu'à la face avant
    camera = Pos(OBJECTIF[0], OBJECTIF[1], z_sense + 1.2) * Box(8.5, 8.5, h_cam,
                                                                 align=(Align.CENTER, Align.CENTER, Align.MIN))
    objectif = Pos(OBJECTIF[0], OBJECTIF[1], H_BOITIER - PAROI - 0.2) * Cylinder(
        2.8, 1.4, align=(Align.CENTER, Align.CENTER, Align.MIN))
    usb = Pos(0, -1.0 - CARTE[1] / 2 + 3.5, z_carte + 1.2) * Box(9.0, 7.0, 3.2,
                                                                 align=(Align.CENTER, Align.CENTER, Align.MIN))
    pastille = Pos(TOUCHE[0], TOUCHE[1], H_BOITIER - PAROI - 0.2) * Cylinder(
        TOUCHE[2] / 2 - 1.5, 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    aimants = [Pos(x, y, -AIMANT_H) * Cylinder(AIMANT_D / 2, AIMANT_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
               for x, y in POS_AIMANTS]
    return {"batterie": bat, "cartes": carte + sense + blindage + usb, "camera": camera, "objectif": objectif,
            "pastille_tactile": pastille, "aimants_couvercle": aimants}


def principal():
    SORTIE.mkdir(parents=True, exist_ok=True)
    pieces = {"boitier": boitier(), "couvercle": couvercle(), "plaque": plaque()}
    pieces |= {k: v for k, v in composants().items() if k != "aimants_couvercle"}
    aim = composants()["aimants_couvercle"]
    pieces["aimants"] = aim[0] + aim[1] + aim[2] + aim[3]
    pieces["aimants_plaque"] = pieces["aimants"].moved(Location((0, 0, 4.0)))
    cotes = {}
    for nom, forme in pieces.items():
        export_stl(forme, str(SORTIE / f"{nom}.stl"))
        if nom in ("boitier", "couvercle", "plaque"):
            export_step(forme, str(SORTIE / f"{nom}.step"))
        bb = forme.bounding_box()
        cotes[nom] = {"x_mm": round(bb.size.X, 2), "y_mm": round(bb.size.Y, 2), "z_mm": round(bb.size.Z, 2),
                      "volume_mm3": round(forme.volume, 1)}
    # contrôles simples : les composants tiennent dans la coque, à distance de la paroi
    interieur = (EXT_L - 2 * PAROI, EXT_P - 2 * PAROI)
    controles = {
        "batterie_tient": BATTERIE[0] < interieur[0] and BATTERIE[1] < interieur[1],
        "carte_tient": CARTE[0] < interieur[0] and CARTE[1] < interieur[1],
        "hauteur_interne_mm": round(H_BOITIER - PAROI, 2),
        "hauteur_empilement_mm": round(0.5 + BATTERIE[2] + 1.0 + CARTE[2], 2),
    }
    controles["empilement_tient"] = controles["hauteur_empilement_mm"] <= controles["hauteur_interne_mm"]
    bilan = {"nature": "modèle conceptuel, non fabriqué ; cotes des composants à vérifier sur pièces réelles",
             "encombrement_porte_mm": [EXT_L, EXT_P, H_BOITIER + H_COUVERCLE], "pieces": cotes,
             "controles": controles, "volume_plastique_cm3": round(
                 (cotes["boitier"]["volume_mm3"] + cotes["couvercle"]["volume_mm3"] + cotes["plaque"]["volume_mm3"])
                 / 1000, 2)}
    (SORTIE / "cotes.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=2))
    print(json.dumps(bilan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    principal()
