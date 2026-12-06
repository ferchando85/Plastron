"""Évaluation E2 : identification de l'équipement (PLAN, section 9).

Deux volets :

- `synthetique` : images GÉNÉRÉES (étiquettes QR et plaques rendues par programme, puis déformées :
  rotation, perspective, flou, éclairage, compression). Mesure la voie QR et la voie plaque (VLM local)
  hors de toute photo réelle. Les résultats portent la mention « synthétique ».
- `photos` : photos réelles D3 prises par l'auteur (dossier de collecte), quand elles existent.

Sorties : resultats/identification/*.json (+ .csv des confusions).

  python scripts/eval_identification.py synthetique [--plaques 48] [--sans-vlm]
  python scripts/eval_identification.py photos --dossier <collecte>
"""
from __future__ import annotations

import argparse
import io
import json
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import segno
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from plastron.config import Config  # noqa: E402
from plastron.outils.identification import IdentifieurCascade, Seuils, charger_plaques  # noqa: E402

SORTIE = RACINE / "resultats" / "identification"
POLICES = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def police(taille: int) -> ImageFont.FreeTypeFont:
    for p in POLICES:
        if Path(p).is_file():
            return ImageFont.truetype(p, taille)
    return ImageFont.load_default(taille)


def fond(r: random.Random, larg: int = 1280, h: int = 960) -> Image.Image:
    """Fond texturé (dégradé + bruit) qui imite vaguement une tôle peinte."""
    base = np.array([r.randint(40, 200) for _ in range(3)], np.float32)
    gy = np.linspace(-r.uniform(0, 50), r.uniform(0, 50), h)[:, None, None]
    bruit = np.random.default_rng(r.randint(0, 2**31)).normal(0, r.uniform(4, 18), (h, larg, 3))
    return Image.fromarray(np.clip(base + gy + bruit, 0, 255).astype(np.uint8))


def deformer(r: random.Random, motif: Image.Image, toile: Image.Image, fraction: float) -> tuple[Image.Image, dict]:
    """Colle `motif` (largeur = fraction de la toile), tourné et en perspective, puis dégrade l'image."""
    larg = max(24, int(toile.width * fraction))
    motif = motif.resize((larg, int(motif.height * larg / motif.width)))
    angle = r.uniform(-35, 35)
    motif = motif.convert("RGBA").rotate(angle, expand=True, resample=Image.BICUBIC)
    # perspective légère : écrasement horizontal ou vertical
    ecrase = r.uniform(0.65, 1.0)
    if r.random() < 0.5:
        motif = motif.resize((max(8, int(motif.width * ecrase)), motif.height))
    else:
        motif = motif.resize((motif.width, max(8, int(motif.height * ecrase))))
    x = r.randint(0, max(0, toile.width - motif.width))
    y = r.randint(0, max(0, toile.height - motif.height))
    toile = toile.copy()
    toile.paste(motif, (x, y), motif)
    flou = r.choice([0, 0, 0.8, 1.5, 2.5])
    if flou:
        toile = toile.filter(ImageFilter.GaussianBlur(flou))
    lum = r.uniform(0.45, 1.3)
    toile = ImageEnhance.Brightness(toile).enhance(lum)
    toile = toile.resize((640, 480))  # résolution envoyée par le client
    qualite = r.choice([45, 60, 75, 85])
    return toile, {"fraction": round(fraction, 3), "angle": round(angle, 1), "ecrase": round(ecrase, 2),
                   "flou": flou, "luminosite": round(lum, 2), "jpeg": qualite}


def en_jpeg(img: Image.Image, qualite: int) -> bytes:
    t = io.BytesIO()
    img.convert("RGB").save(t, "JPEG", quality=qualite)
    return t.getvalue()


def etiquette_qr(texte: str, legende: str) -> Image.Image:
    t = io.BytesIO()
    segno.make(texte, error="m").save(t, kind="png", scale=10, border=3)
    qr = Image.open(io.BytesIO(t.getvalue())).convert("RGB")
    img = Image.new("RGB", (qr.width, qr.height + 60), "white")
    img.paste(qr, (0, 0))
    ImageDraw.Draw(img).text((12, qr.height + 8), legende, fill="black", font=police(36))
    return img


def plaque(champs: list[tuple[str, str]]) -> Image.Image:
    img = Image.new("RGB", (760, 90 + 70 * len(champs)), (198, 200, 196))
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, img.width - 7, img.height - 7], outline=(40, 40, 40), width=5)
    for i, (k, v) in enumerate(champs):
        d.text((30, 30 + 70 * i), f"{k}", fill=(30, 30, 30), font=police(30))
        d.text((300, 26 + 70 * i), v, fill=(10, 10, 10), font=police(38))
    for cx, cy in [(22, 22), (img.width - 22, 22), (22, img.height - 22), (img.width - 22, img.height - 22)]:
        d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=(90, 90, 90))
    return img


# ----------------------------------------------------------------------------- QR
def eval_qr(r: random.Random, ident: IdentifieurCascade, n_par_machine: int = 100) -> dict:
    connus = sorted(ident.connus)
    cas = [(m, f"PLASTRON:{m}") for m in connus for _ in range(n_par_machine)]
    cas += [(None, f"PLASTRON:ZZZ-{i:02d}") for i in range(50)]  # étiquette d'un équipement absent du registre
    cas += [(None, None) for _ in range(50)]  # aucune étiquette
    lignes = []
    for attendu, texte in cas:
        toile = fond(r)
        meta = {}
        if texte:
            toile, meta = deformer(r, etiquette_qr(texte, texte.split(":")[1]), toile, r.uniform(0.06, 0.35))
        else:
            toile = toile.resize((640, 480))
        jpeg = en_jpeg(toile, meta.get("jpeg", 75))
        t0 = time.perf_counter()
        lus = ident.voie_qr(jpeg)
        ms = (time.perf_counter() - t0) * 1000
        lu = lus[0].machine_id if len(lus) == 1 else None
        lignes.append({"attendu": attendu, "lu": lu, "ms": ms, **meta})
    positifs = [x for x in lignes if x["attendu"]]
    negatifs = [x for x in lignes if not x["attendu"]]
    par_taille = {}
    for borne in [(0.06, 0.10), (0.10, 0.15), (0.15, 0.25), (0.25, 0.36)]:
        sel = [x for x in positifs if borne[0] <= x["fraction"] < borne[1]]
        par_taille[f"{borne[0]:.2f}-{borne[1]:.2f}"] = {"n": len(sel), "lecture": _taux(sel, lambda x: x["lu"] == x["attendu"])}
    par_flou = {str(f): {"n": len(s), "lecture": _taux(s, lambda x: x["lu"] == x["attendu"])}
                for f in sorted({x["flou"] for x in positifs}) for s in [[x for x in positifs if x["flou"] == f]]}
    return {
        "n_positifs": len(positifs), "n_negatifs": len(negatifs),
        "lecture_correcte": _taux(positifs, lambda x: x["lu"] == x["attendu"]),
        "non_lu": _taux(positifs, lambda x: x["lu"] is None),
        "mauvais_equipement": sum(1 for x in lignes if x["lu"] and x["lu"] != x["attendu"]),
        "abstention_negatifs": _taux(negatifs, lambda x: x["lu"] is None),
        "par_taille_relative": par_taille, "par_flou_gaussien": par_flou,
        "ms_p50": round(statistics.median(x["ms"] for x in lignes), 1),
    }


# ----------------------------------------------------------------------------- plaque
FABRICANTS = ["FAB-ALPHA", "FAB-BRAVO", "FAB-CHARLIE", "FAB-DELTA"]  # fabricants fictifs


def cas_plaques(r: random.Random, n: int) -> list[tuple[str | None, list[tuple[str, str]], str]]:
    plaques = charger_plaques()
    ids = sorted(plaques)
    cas = []
    for i in range(n):
        if i % 4 == 3:  # plaque d'un équipement absent du registre
            cas.append((None, [("MANUFACTURER", r.choice(FABRICANTS)), ("MODEL", f"XR-{r.randint(100, 999)}"),
                               ("SERIAL NO", f"QA-{r.randint(10, 99)}-{r.randint(100000, 999999)}")], "inconnu"))
            continue
        m = ids[i % len(ids)]
        p = plaques[m]
        variante = ["serie", "modele", "actif"][(i // len(ids)) % 3]
        champs = [("MANUFACTURER", r.choice(FABRICANTS)), ("MODEL", p["modele_plaque"][0])]
        if variante in ("serie", "actif"):
            champs.append(("SERIAL NO", p["numeros_serie"][0]))
        if variante == "actif":
            champs.append(("ASSET ID", m))
        cas.append((m, champs, variante))
    return cas


def eval_plaques(r: random.Random, ident: IdentifieurCascade, n: int) -> tuple[dict, list[dict]]:
    lignes = []
    for attendu, champs, variante in cas_plaques(r, n):
        toile, meta = deformer(r, plaque(champs), fond(r), r.uniform(0.35, 0.75))
        jpeg = en_jpeg(toile, meta["jpeg"])
        t0 = time.perf_counter()
        cands, details = ident.voie_plaque(jpeg)
        ms = (time.perf_counter() - t0) * 1000
        ids = [c.machine_id for c in cands]
        lignes.append({"attendu": attendu, "variante": variante, "candidats": ids, "regle": details.get("regle", ""),
                       "lu": details.get("plaque", {}), "ms": round(ms), **meta})

    def correct(x):  # le bon équipement seul, ou l'ensemble attendu quand seul le modèle est lisible
        if x["attendu"] is None:
            return not x["candidats"]
        if x["variante"] == "modele":
            return x["attendu"] in x["candidats"]
        return x["candidats"] == [x["attendu"]]

    par_variante = {}
    for v in ["serie", "actif", "modele", "inconnu"]:
        sel = [x for x in lignes if x["variante"] == v]
        par_variante[v] = {"n": len(sel), "correct": _taux(sel, correct),
                           "mauvais_equipement": sum(1 for x in sel if x["candidats"] and x["attendu"] not in x["candidats"])}
    resume = {
        "n": len(lignes), "correct": _taux(lignes, correct), "par_variante": par_variante,
        "mauvais_equipement": sum(1 for x in lignes if x["candidats"] and x["attendu"] not in x["candidats"]),
        "ms_p50": round(statistics.median(x["ms"] for x in lignes)),
        "ms_p95": round(float(np.percentile([x["ms"] for x in lignes], 95))),
    }
    return resume, lignes


# ----------------------------------------------------------------------------- photos D3 (voie visuelle)
def eval_photos(dossier: Path, encodeur_onnx: Path, nom: str, n_ref: int, seuils) -> tuple[dict, list[dict]]:
    """Photos réelles rangées par équipement (<dossier>/<equipement>/*.jpg). Les n_ref premières photos
    (ordre des noms) servent de références ; les autres sont des essais. Les dossiers « inconnu_* » ne
    servent qu'aux essais : la bonne réponse y est l'abstention."""
    from plastron.vision.embeddings import Encodeur, IndexVisuel

    enc = Encodeur(encodeur_onnx, nom)
    refs, etiq, essais = [], [], []
    for d in sorted(x for x in dossier.iterdir() if x.is_dir()):
        photos = sorted(d.glob("*.jpg"))
        if d.name.startswith("inconnu"):
            essais += [(None, f) for f in photos]
            continue
        for f in photos[:n_ref]:
            refs.append(enc.encoder(f.read_bytes()))
            etiq.append(d.name)
        essais += [(d.name, f) for f in photos[n_ref:]]
    index = IndexVisuel(np.stack(refs), etiq)
    lignes = []
    for attendu, f in essais:
        t0 = time.perf_counter()
        classement = index.classer(enc.encoder(f.read_bytes()))
        ms = (time.perf_counter() - t0) * 1000
        (top, s1), s2 = classement[0], (classement[1][1] if len(classement) > 1 else -1.0)
        decide = top if s1 >= seuils.visuel_min and s1 - s2 >= seuils.visuel_marge else None
        lignes.append({"attendu": attendu, "top1": top, "s1": round(s1, 4), "s2": round(s2, 4), "decision": decide,
                       "fichier": f.name, "ms": round(ms, 1)})
    connus = [x for x in lignes if x["attendu"]]
    inconnus = [x for x in lignes if not x["attendu"]]
    resume = {
        "encodeur": nom, "n_equipements": len(set(etiq)), "n_references": len(refs), "n_essais_connus": len(connus),
        "n_essais_inconnus": len(inconnus), "seuils": vars(seuils),
        "top1_brut": _taux(connus, lambda x: x["top1"] == x["attendu"]),
        "decision_correcte": _taux(connus, lambda x: x["decision"] == x["attendu"]),
        "abstention_connus": _taux(connus, lambda x: x["decision"] is None),
        "mauvais_equipement": sum(1 for x in lignes if x["decision"] and x["decision"] != x["attendu"]),
        "abstention_inconnus": _taux(inconnus, lambda x: x["decision"] is None),
        "ms_p50": round(statistics.median(x["ms"] for x in lignes), 1) if lignes else None,
    }
    return resume, lignes


def _taux(lst, pred) -> float | None:
    return round(sum(1 for x in lst if pred(x)) / len(lst), 4) if lst else None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("volet", choices=["synthetique", "photos"])
    p.add_argument("--dossier", type=Path, help="photos D3 rangées par équipement")
    p.add_argument("--encodeur", default="dinov2_small")
    p.add_argument("--n-ref", type=int, default=5)
    p.add_argument("--graine", type=int, default=2026)
    p.add_argument("--plaques", type=int, default=48)
    p.add_argument("--sans-vlm", action="store_true")
    p.add_argument("--largeur-qr", type=int, default=None, help="version candidate : image réduite avant la lecture QR")
    p.add_argument("--nom", default="e2_synthetique", help="nom du fichier de résultats")
    a = p.parse_args()
    if a.volet == "photos":

        config = Config.depuis_environnement()
        onnx = config.dossier_modeles / "vision" / f"{a.encodeur}.onnx"
        resume, lignes = eval_photos(a.dossier, onnx, a.encodeur, a.n_ref, Seuils())
        SORTIE.mkdir(parents=True, exist_ok=True)
        resume = {"nature": "photos réelles D3 prises par l'auteur", "date": time.strftime("%Y-%m-%d"), **resume}
        (SORTIE / f"e2_photos_{a.encodeur}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
        (SORTIE / f"e2_photos_{a.encodeur}_detail.json").write_text(json.dumps(lignes, ensure_ascii=False, indent=1))
        print(json.dumps(resume, ensure_ascii=False, indent=2))
        return 0
    r = random.Random(a.graine)
    np.random.seed(a.graine)
    llm = None
    config = Config()
    if not a.sans_vlm:
        from plastron.llm import ClientLLM

        llm = ClientLLM(modele=config.modele_llm)
    ident = IdentifieurCascade(llm=llm, seuils=Seuils(largeur_qr=a.largeur_qr))
    SORTIE.mkdir(parents=True, exist_ok=True)
    res = {
        "nature": "synthétique : images générées par programme, aucune photo réelle",
        "graine": a.graine, "date": time.strftime("%Y-%m-%d"), "machine": "Mac mini M4 Pro (QR sur processeur ; VLM des plaques par Ollama sur le GPU intégré, Metal)",
        "largeur_qr": a.largeur_qr, "qr": eval_qr(r, ident),
    }
    if llm:
        resume, lignes = eval_plaques(r, ident, a.plaques)
        res["plaque"] = resume | {"modele_vlm": config.modele_llm}
        (SORTIE / "e2_synthetique_plaques_detail.json").write_text(json.dumps(lignes, ensure_ascii=False, indent=1))
    (SORTIE / f"{a.nom}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
