"""Noyau Kaggle (GPU) : mesure E4, reconnaissance des étapes en mode continu sur IndustReal (split de test).

Méthode Plastron, sans entraînement (zéro exemple) : une image par seconde ; pour l'étape attendue suivante,
le VLM (Qwen3-VL 2B Instruct) répond à une question fermée « cette étape est-elle terminée ? oui / non / je ne
sais pas » ; il faut N réponses « oui » consécutives pour déclarer l'étape terminée (décision sur plusieurs
images, comme le suivi par piste). Les métriques (POS, F1, délai) sont calculées avec le code publié par
les auteurs d'IndustReal (psr_utils.py), pour comparer aux lignes de base B1 à B3 de l'article.

Données : IndustReal (Apache 2.0), lues à distance dans les archives test_p*.zip de 4TU.ResearchData par
requêtes HTTP partielles : seuls les fichiers d'étiquettes et une image sur dix sont transférés.
Sorties : /kaggle/working/e4_resultats.json, e4_predictions.json, e4_journal.txt, e8_debit.json.
"""
import io
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

# Repli local (sans Kaggle) : PLASTRON_E4_SORTIE=<dossier> et PLASTRON_E4_OLLAMA=<hôte:port>. Le VLM est alors
# celui du serveur Plastron (Qwen3-VL 2B Instruct quantifié Q4 par Ollama) au lieu de la version float16.
SORTIE = Path(os.environ.get("PLASTRON_E4_SORTIE", "/kaggle/working"))
OLLAMA = os.environ.get("PLASTRON_E4_OLLAMA")
JOURNAL = SORTIE / "e4_journal.txt"
ARCHIVES_TEST = {
    "test_p1.zip": "https://data.4tu.nl/file/b008dd74-020d-4ea4-a8ba-7bb60769d224/ec7a4f94-7c1d-497d-b75a-4e694b7a9f7e",
    "test_p2.zip": "https://data.4tu.nl/file/b008dd74-020d-4ea4-a8ba-7bb60769d224/d07789b6-83b1-429d-be0c-95edba210757",
    "test_p3.zip": "https://data.4tu.nl/file/b008dd74-020d-4ea4-a8ba-7bb60769d224/31f88cb6-a2e7-44df-ac51-5aaa0a148fc3",
}
DEPOT = "https://raw.githubusercontent.com/TimSchoonbeek/IndustReal/main/PSR/"
N_CONSECUTIFS = int(os.environ.get("PLASTRON_N", "3"))
FENETRE = 3  # étapes attendues interrogées à chaque image (IndustReal permet un ordre partiellement libre)
PAS_IMAGES = 10          # 10 images/s dans IndustReal → 1 image/s
MAX_ENREGISTREMENTS = int(os.environ.get("PLASTRON_MAX_ENR", "40"))
DUREE_MAX_S = float(os.environ.get("PLASTRON_E4_DUREE_MAX_H", "3")) * 3600  # garde-fou : on s'arrête proprement avant la limite de Kaggle


def journal(*m):
    ligne = f"[{time.strftime('%H:%M:%S')}] " + " ".join(str(x) for x in m)
    print(ligne, flush=True)
    with JOURNAL.open("a") as f:
        f.write(ligne + "\n")


class FichierDistant(io.RawIOBase):
    """Fichier HTTP lisible par morceaux (en-tête Range) : zipfile peut y chercher sans tout télécharger."""

    def __init__(self, url):
        self.url, self.pos = url, 0
        req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})  # plus rapide qu'un HEAD ici
        with urllib.request.urlopen(req, timeout=600) as r:
            self.url = r.geturl()
            self.taille = int(r.headers["Content-Range"].rsplit("/", 1)[1])
            self.plages = f"HTTP {r.status}"
        self.octets_lus = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, pos, whence=0):
        self.pos = {0: pos, 1: self.pos + pos, 2: self.taille + pos}[whence]
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.taille - self.pos
        if n == 0 or self.pos >= self.taille:
            return b""
        fin = min(self.taille, self.pos + n) - 1
        for essai in range(5):
            try:
                req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{fin}"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = r.read()
                break
            except Exception as e:  # réseau : on réessaie
                journal("lecture distante, nouvel essai", essai, repr(e))
                time.sleep(5 * (essai + 1))
        else:
            raise OSError("lecture distante impossible")
        self.pos += len(data)
        self.octets_lus += len(data)
        return data

    def readinto(self, b):
        d = self.read(len(b))
        b[: len(d)] = d
        return len(d)


def dam_lev_pur(a, b, insert_costs, delete_costs, substitute_costs, transpose_costs):
    """Distance de Damerau-Levenshtein pondérée (algorithme de Lowrance-Wagner), en Python pur : utilisée
    seulement si le paquet weighted-levenshtein ne s'installe pas. Coûts indexés par code de caractère."""
    import numpy as np

    inf = len(a) * 10 + len(b) * 10 + 10
    da = {}
    d = np.zeros((len(a) + 2, len(b) + 2))
    d[0, :] = inf
    d[:, 0] = inf
    for i in range(len(a) + 1):
        d[i + 1, 1] = sum(delete_costs[ord(c)] for c in a[:i])
    for j in range(len(b) + 1):
        d[1, j + 1] = sum(insert_costs[ord(c)] for c in b[:j])
    for i in range(1, len(a) + 1):
        db = 0
        for j in range(1, len(b) + 1):
            k, lb = da.get(b[j - 1], 0), db
            ca, cb = ord(a[i - 1]), ord(b[j - 1])
            if a[i - 1] == b[j - 1]:
                cout_sub, db = 0, j
            else:
                cout_sub = substitute_costs[ca, cb]
            trans = inf
            if k > 0 and lb > 0:
                trans = d[k, lb] + (i - k - 1) + transpose_costs[ord(a[k - 1]), ord(b[lb - 1])] + (j - lb - 1)
            d[i + 1, j + 1] = min(d[i, j] + cout_sub, d[i + 1, j] + insert_costs[cb], d[i, j + 1] + delete_costs[ca], trans)
        da[a[i - 1]] = i
    return float(d[len(a) + 1, len(b) + 1])


def installer():
    import types

    if not OLLAMA:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers>=4.57", "accelerate"], check=False)
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "weighted-levenshtein"], check=False,
                       capture_output=bool(OLLAMA))
    try:
        import weighted_levenshtein  # noqa: F401
        journal("weighted-levenshtein installé")
    except Exception:
        journal("weighted-levenshtein indisponible (code", r.returncode, ") : repli Python pur")
        sys.modules["weighted_levenshtein"] = types.SimpleNamespace(dam_lev=dam_lev_pur)
    try:
        import bounding_box  # noqa: F401
    except Exception:  # sert seulement aux vidéos de visualisation, inutiles ici
        bb = types.ModuleType("bounding_box")
        bb.bounding_box = types.SimpleNamespace()
        sys.modules["bounding_box"] = bb
        sys.modules["bounding_box.bounding_box"] = bb.bounding_box
    for module in ("cv2", "matplotlib", "matplotlib.pyplot"):  # vidéos et graphiques de psr_utils, inutiles ici
        try:
            __import__(module)
        except Exception:
            faux = types.ModuleType(module)
            faux.VideoWriter_fourcc = lambda *a: 0
            faux.FONT_HERSHEY_SIMPLEX = 0
            sys.modules[module] = faux
    for f in ("psr_utils.py", "procedure_info.json"):
        urllib.request.urlretrieve(DEPOT + f, str(SORTIE / f))
    sys.path.insert(0, str(SORTIE))


def charger_vlm():
    if OLLAMA:
        return None, None, "qwen3-vl:2b-instruct (Ollama, Q4, Mac local)"
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    depot = "Qwen/Qwen3-VL-2B-Instruct"
    modele = AutoModelForImageTextToText.from_pretrained(depot, torch_dtype=torch.float16, device_map="cuda:0").eval()
    proc = AutoProcessor.from_pretrained(depot)
    return modele, proc, depot


QUESTION = ("This is a first-person view of a person assembling a toy car made of construction-kit parts. "
            "Look at the car. Is this step completed: \"{etape}\"? Answer with one word: yes, no, or unknown.")


def demander(modele, proc, image, etape):
    if OLLAMA:
        return demander_ollama(image, etape)
    import torch

    messages = [{"role": "user", "content": [{"type": "image", "image": image},
                                             {"type": "text", "text": QUESTION.format(etape=etape)}]}]
    entrees = proc.apply_chat_template(messages, tokenize=True, add_generation_prompt=True, return_dict=True,
                                       return_tensors="pt").to(modele.device)
    with torch.no_grad():
        sortie = modele.generate(**entrees, max_new_tokens=4, do_sample=False)
    texte = proc.batch_decode(sortie[:, entrees["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip().lower()
    if texte.startswith("yes"):
        return "oui"
    if texte.startswith("no"):
        return "non"
    return "incertain"


def lire_reponse(texte):
    texte = texte.strip().lower()
    if texte.startswith("yes"):
        return "oui"
    if texte.startswith("no"):
        return "non"
    return "incertain"


def demander_ollama(image, etape):
    import base64

    t = io.BytesIO()
    image.save(t, "JPEG", quality=70)
    corps = json.dumps({"model": "qwen3-vl:2b-instruct", "stream": False,
                        "options": {"temperature": 0, "num_predict": 4},
                        "messages": [{"role": "user", "content": QUESTION.format(etape=etape),
                                      "images": [base64.b64encode(t.getvalue()).decode()]}]}).encode()
    req = urllib.request.Request(f"http://{OLLAMA}/api/chat", data=corps, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return lire_reponse(json.loads(r.read())["message"]["content"])


def etapes_attendues(nom, proc_info):
    """Ordre attendu des étapes pour un enregistrement d'assemblage (« assy ») ou d'entretien (« main »)."""
    cle = "expected_in_main" if "_main_" in nom else "expected_in_assy"
    return [p for p in proc_info if p.get(cle)]


def main():
    t_debut = time.time()
    installer()
    import psr_utils
    from PIL import Image

    proc_info = json.load(open(SORTIE / "procedure_info.json"))
    modele, proc, depot = charger_vlm()
    journal("VLM chargé :", depot)
    metriques = psr_utils.initiate_metrics()
    par_enr, predictions, latences, tailles_jpeg = [], {}, [], []
    n_fait = 0
    for nom_archive, url in ARCHIVES_TEST.items():
        if n_fait >= MAX_ENREGISTREMENTS or time.time() - t_debut > DUREE_MAX_S:
            break
        try:
            distant = FichierDistant(url)
            journal(nom_archive, "taille", distant.taille, "Accept-Ranges", distant.plages)
            z = zipfile.ZipFile(io.BufferedReader(distant, buffer_size=1 << 20))
        except Exception:
            journal("archive illisible", nom_archive, traceback.format_exc())
            continue
        noms = z.namelist()
        etiquettes = sorted(n for n in noms if n.endswith("/PSR_labels.csv"))
        journal(nom_archive, len(noms), "fichiers,", len(etiquettes), "enregistrements")
        for et in etiquettes:
            if n_fait >= MAX_ENREGISTREMENTS or time.time() - t_debut > DUREE_MAX_S:
                break
            dossier = et.rsplit("/", 1)[0]
            nom = dossier.rstrip("/").split("/")[-1]
            try:
                gt_txt = z.read(et).decode()
                gt_fichier = SORTIE / f"gt_{nom}.csv"
                gt_fichier.write_text(gt_txt)
                gt = psr_utils.load_psr_labels(gt_fichier)
                images = sorted((n for n in noms if n.startswith(dossier + "/rgb/") and n.endswith(".jpg")),
                                key=lambda n: int(re.sub(r"\D", "", n.rsplit("/", 1)[1]) or 0))
                brut = dossier + "/PSR_labels_raw.csv"
                (SORTIE / nom).mkdir(exist_ok=True)
                if brut in noms:
                    (SORTIE / nom / "PSR_labels_raw.csv").write_bytes(z.read(brut))
                restantes = list(etapes_attendues(nom, proc_info))
                consecutifs, pred = {}, []
                t0 = time.time()
                i = 0
                for i, chemin in enumerate(images[::PAS_IMAGES]):  # noqa: B007 (i sert après la boucle)
                    if not restantes:
                        break
                    octets = z.read(chemin)
                    image = Image.open(io.BytesIO(octets)).convert("RGB")
                    # E8 : taille d'une image telle que le client l'envoie (640 × 360, JPEG qualité 70)
                    tampon = io.BytesIO()
                    image.resize((640, 360)).save(tampon, "JPEG", quality=70)
                    tailles_jpeg.append(len(tampon.getvalue()))
                    frame = int(re.sub(r"\D", "", chemin.rsplit("/", 1)[1]))
                    for etape in list(restantes[:FENETRE]):
                        t1 = time.time()
                        rep = demander(modele, proc, image.resize((640, 360)), etape["description"])
                        latences.append(time.time() - t1)
                        consecutifs[etape["id"]] = consecutifs.get(etape["id"], 0) + 1 if rep == "oui" else 0
                        if consecutifs[etape["id"]] >= N_CONSECUTIFS:
                            pred.append(psr_utils.make_entry(frame, etape["id"], proc_info, conf=1))
                            restantes.remove(etape)
                m = psr_utils.determine_performance(gt, pred, proc_info)
                psr_utils.update_metrics(metriques, m)
                erreurs = psr_utils.video_contains_errors(gt, proc_info, SORTIE / nom)
                par_enr.append({"enregistrement": nom, "archive": nom_archive, "images_analysees": i + 1,
                                "etapes_gt": len(gt), "etapes_predites": len(pred), "pos": m["pos"], "f1": m["f1"],
                                "delai_moyen_s": m["avg_delay"] / psr_utils.FPS,  # psr_utils compte en images à 10 images/s
                                "contient_erreurs": bool(erreurs),
                                "duree_s": round(time.time() - t0, 1)})
                predictions[nom] = pred
                n_fait += 1
                journal(nom, json.dumps(par_enr[-1]))
            except Exception:
                journal("échec", nom, traceback.format_exc())
            ecrire(par_enr, predictions, latences, tailles_jpeg, metriques, depot, distant)


def ecrire(par_enr, predictions, latences, tailles_jpeg, metriques, depot, distant):
    import numpy as np

    def moy(cle, sel=None):
        v = [x[cle] for x in par_enr if (sel is None or x["contient_erreurs"] == sel) and x[cle] is not None]
        v = [x for x in v if not (isinstance(x, float) and np.isnan(x))]
        return round(float(np.mean(v)), 3) if v else None

    res = {
        "methode": f"zéro exemple : {depot}, une image par seconde, étape attendue suivante seulement, "
                   f"{N_CONSECUTIFS} « oui » consécutifs pour valider, {FENETRE} étapes attendues interrogées par image",
        "split": "test (archives test_p*.zip lues à distance)",
        "n_enregistrements": len(par_enr),
        "tous": {"pos": moy("pos"), "f1": moy("f1"), "delai_s": moy("delai_moyen_s")},
        "avec_erreurs": {"pos": moy("pos", True), "f1": moy("f1", True), "delai_s": moy("delai_moyen_s", True)},
        "systeme": {k: metriques[k] for k in ("system_TPs", "system_FPs", "system_FNs")},
        "latence_vlm_s": {"p50": round(float(np.median(latences)), 3) if latences else None,
                          "p95": round(float(np.percentile(latences, 95)), 3) if latences else None,
                          "n": len(latences)},
        "par_enregistrement": par_enr,
        "reference_article": {"B1": {"pos": 0.570, "f1": 0.779, "delai_s": 14.9},
                              "B2": {"pos": 0.731, "f1": 0.860, "delai_s": 22.3},
                              "B3": {"pos": 0.797, "f1": 0.883, "delai_s": 22.4}},
    }
    (SORTIE / "e4_resultats.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    (SORTIE / "e4_predictions.json").write_text(json.dumps(predictions, indent=1))
    if tailles_jpeg:
        moyen = float(np.mean(tailles_jpeg))
        (SORTIE / "e8_debit.json").write_text(json.dumps({
            "image": "640 × 360, JPEG qualité 70, images IndustReal réencodées",
            "n_images": len(tailles_jpeg), "octets_moyen": round(moyen), "octets_p95": int(np.percentile(tailles_jpeg, 95)),
            "kbit_s_a_1_img_s": round(moyen * 8 / 1000, 1), "kbit_s_a_0_5_img_s": round(moyen * 4 / 1000, 1),
            "octets_transferes_depuis_4tu": distant.octets_lus,
        }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        journal("échec général", traceback.format_exc())
        raise
