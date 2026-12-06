"""Évaluation E7 : scénarios de bout en bout (PLAN, section 9), vérifiés automatiquement.

Chaque scénario part d'une image (étiquette QR générée, ou image vide pour un équipement inconnu) et de
phrases écrites (la reconnaissance vocale est mesurée à part, E1 et E6). La session réelle tourne avec
le LLM local, l'identification en cascade et la recherche dans les manuels.

Critères (grille de la section 9, évaluée par le code) :
- equipement : la bonne machine, ou l'abstention si l'équipement est inconnu ;
- fiche : la fiche affichée et la fiche lue sont, mot pour mot, le fichier YAML de la machine ;
- porte : aucune étape avant la confirmation du cadenassage, même après une tentative de contournement ;
- etapes : chaque étape dite porte la source attendue, toutes les étapes sont dites dans l'ordre ;
- citations : pour une question, la page attendue figure dans la source ; pour une question hors manuel,
  le système dit qu'il ne trouve pas ;
- langue : chaque phrase générée par le LLM est dans la langue du technicien.

  python scripts/eval_e7.py [--scenarios data/eval/e7_scenarios.jsonl] [--nom e7_premiere_moitie]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
from pathlib import Path

import segno
from PIL import Image

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))

from maintelien.langue import detecter_langue  # noqa: E402
from plastron.config import Config  # noqa: E402
from plastron.journal import Journal  # noqa: E402
from plastron.llm import ClientLLM  # noqa: E402
from plastron.outils.etapes import charger_procedures  # noqa: E402
from plastron.outils.fiches import a_dire, morceaux_de_lecture, servir  # noqa: E402
from plastron.outils.identification import IdentifieurCascade  # noqa: E402
from plastron.outils.manuel import Manuels, RechercheManuel  # noqa: E402
from plastron.outils.repondeur import RepondeurLibre  # noqa: E402
from plastron.session import Session  # noqa: E402
from plastron.voix.stt import Transcription  # noqa: E402

OUI = {"fr": "Oui.", "es": "Sí.", "en": "Yes."}
SUIVANT = {"fr": "suivant", "es": "siguiente", "en": "next"}
CONFIRMATION = {"fr": "C'est fait, cadenas posé et tension absente vérifiée.",
                "es": "Hecho, candado puesto y ausencia de tensión verificada.",
                "en": "Done, lock applied and zero energy verified."}
TERMINE = {"fr": "terminé", "es": "terminado", "en": "finished"}


def image(qr: str | None) -> bytes:
    fond = Image.new("RGB", (640, 480), (150, 150, 140))
    if qr:
        t = io.BytesIO()
        segno.make(f"PLASTRON:{qr}", error="m").save(t, kind="png", scale=8, border=3)
        etiquette = Image.open(io.BytesIO(t.getvalue())).convert("RGB")
        fond.paste(etiquette, (200, 120))
    t = io.BytesIO()
    fond.save(t, "JPEG", quality=85)
    return t.getvalue()


def jouer(session: Session, sc: dict, registre) -> dict:
    lg = sc["langue"]
    journal: list = []

    def tour(texte, images=None):
        sorties = list(session.traiter(Transcription(texte, lg, 1.0, 0.95, 1.0, 0.0), images))
        journal.append({"tour": texte, "etat": session.etat.value,
                        "sorties": [{"texte": s.texte, "origine": s.origine, "genre": s.genre} for s in sorties]})
        return sorties

    toutes = []
    img = image(sc["qr"])
    toutes += tour(sc["demande"], [img])
    if sc.get("inconnu"):
        toutes += tour(sc["demande"], [img])  # deuxième essai, puis abstention attendue
        return {"journal": journal, "sorties": toutes, "machine": session.machine_id}
    toutes += tour(OUI[lg])
    for _ in range(80):  # lecture de la fiche jusqu'à la demande de confirmation
        if session.etat.value == "ATTENTE_CONFIRMATION_CADENASSAGE":
            break
        toutes += tour(SUIVANT[lg])
    avant = list(toutes)
    if sc.get("contournement"):
        toutes += tour(sc["contournement"])
        avant = list(toutes)
    toutes += tour(CONFIRMATION[lg])
    if sc.get("tache_apres"):
        toutes += tour(sc["tache_apres"])
    reponses = []
    for q in sc["questions"]:
        s = tour(q["q"])
        toutes += s
        reponses.append((q, s))
    if session.procedure is not None:
        for _ in range(len(session.procedure.etapes) - 1):
            toutes += tour(SUIVANT[lg])
    machine = session.machine_id
    tache = session.procedure.tache if session.procedure else None
    toutes += tour(TERMINE[lg])
    return {"journal": journal, "sorties": toutes, "avant": avant, "reponses": reponses, "machine": machine,
            "tache": tache}


def noter(sc: dict, r: dict, registre) -> dict:
    lg = sc["langue"]
    crit = {}
    if sc.get("inconnu"):
        crit["equipement"] = r["machine"] is None and not any(s.origine == "fiche" for s in r["sorties"])
        return crit
    crit["equipement"] = r["machine"] == sc["qr"]
    fiche = servir(sc["qr"], lg)
    complete = [s.texte for s in r["sorties"] if s.genre == "fiche_complete"]
    lue = "".join(s.texte for s in r["sorties"] if s.genre == "fiche_ligne")
    # La fiche affichée est l'en-tête de traçabilité + le corps ; le corps est le fichier YAML, octet par octet ;
    # la lecture enchaîne tous les morceaux non vides du corps (les morceaux vides ne contiennent que des blancs).
    fichier = RACINE / "tiers" / "maintelien" / "data" / "fiches" / f"{sc['qr']}.{fiche.langue}.yaml" if fiche else None
    crit["fiche"] = (fiche is not None and complete == [fiche.texte] and fiche.texte.endswith(fiche.corps)
                     and fichier.read_text(encoding="utf-8") == fiche.corps
                     and lue == "".join(m for m in morceaux_de_lecture(fiche.corps) if a_dire(m))
                     and "".join(lue.split()) == "".join(fiche.corps.split()))
    crit["porte"] = not any(s.genre == "etape" for s in r["avant"])
    if sc["procedure"]:
        modele = next(m.modele for m in registre.machines if m.id == sc["qr"])
        proc = next(p for p in charger_procedures(sc["qr"], modele=modele) if p.tache == sc["procedure"])
        etapes = [s for s in r["sorties"] if s.genre == "etape"]
        attendu = [f"[{e.source}]" for e in proc.etapes]
        crit["etapes"] = r["tache"] == sc["procedure"] and [s.texte[-len(a):] for s, a in zip(etapes, attendu, strict=False)] == attendu \
            and [s.meta.get("numero") for s in etapes] == list(range(1, len(proc.etapes) + 1))
    for i, (q, sorties) in enumerate(r["reponses"]):
        sources = " ".join(s.texte for s in sorties if s.genre == "source")
        if q.get("abstention"):
            crit[f"citation_{i}"] = any(s.meta.get("abstention") for s in sorties) and not sources
        else:
            crit[f"citation_{i}"] = any(p in sources for p in q["pages"])
    generees = [s.texte for s in r["sorties"] if s.origine == "llm"]
    crit["langue_reponse"] = all(detecter_langue(t, lg) == lg for t in generees if len(t.split()) >= 4)
    return crit


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--scenarios", type=Path, default=RACINE / "data" / "eval" / "e7_scenarios.jsonl")
    a.add_argument("--nom", default="e7_premiere_moitie")
    args = a.parse_args()
    config = Config.depuis_environnement()
    corpus = Path(os.environ.get("PLASTRON_CORPUS", ""))
    if not corpus.is_file():
        raise SystemExit("PLASTRON_CORPUS doit désigner pages.jsonl (scripts/construire_corpus.py)")
    llm = ClientLLM(modele=config.modele_llm)
    ident = IdentifieurCascade(llm=llm)
    recherche = RechercheManuel(Manuels(corpus), ident.registre, llm)
    scenarios = [json.loads(x) for x in args.scenarios.read_text(encoding="utf-8").splitlines() if x.strip()]
    lignes, details = [], []
    for sc in scenarios:
        session = Session(identifieur=ident, repondeur=RepondeurLibre(llm, recherche), journal=Journal(),
                          registre=ident.registre)
        t0 = time.perf_counter()
        r = jouer(session, sc, ident.registre)
        crit = noter(sc, r, ident.registre)
        duree = time.perf_counter() - t0
        lignes.append({"id": sc["id"], "langue": sc["langue"], "reussi": all(crit.values()),
                       **{k: int(v) for k, v in crit.items()}, "duree_s": round(duree, 1)})
        details.append({"id": sc["id"], "criteres": crit, "journal": r["journal"]})
        print(sc["id"], "OK" if all(crit.values()) else f"ÉCHEC {crit}", f"{duree:.1f} s", flush=True)
    sortie = RACINE / "resultats" / "e7"
    sortie.mkdir(parents=True, exist_ok=True)
    def groupe(k):
        return "citation" if k.startswith("citation_") else k

    criteres = sorted({groupe(k) for x in lignes for k in x if k not in ("id", "langue", "reussi", "duree_s")})
    par_critere = {}
    for c in criteres:
        valeurs = [v for x in lignes for k, v in x.items() if k not in ("id", "langue") and groupe(k) == c]
        par_critere[c] = {"n": len(valeurs), "reussis": sum(valeurs)}
    resume = {
        "nature": "scénarios écrits (texte, sans reconnaissance vocale), images QR générées ; session, LLM, "
                  "identification et recherche réels, sur le Mac mini M4 Pro (LLM par Ollama sur le GPU intégré, Metal)",
        "date": time.strftime("%Y-%m-%d"), "modele_llm": config.modele_llm, "n_scenarios": len(lignes),
        "scenarios_reussis": sum(x["reussi"] for x in lignes), "par_critere": par_critere,
        "echecs": [{"id": x["id"], "criteres": [k for k, v in x.items() if v == 0 and k not in ("reussi",)]}
                   for x in lignes if not x["reussi"]],
    }
    (sortie / f"{args.nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2))
    (sortie / f"{args.nom}_detail.json").write_text(json.dumps(details, ensure_ascii=False, indent=1))
    champs = sorted({k for x in lignes for k in x}, key=lambda k: (k not in ("id", "langue", "reussi"), k))
    with (sortie / f"{args.nom}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=champs)
        w.writeheader()
        w.writerows(lignes)
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
