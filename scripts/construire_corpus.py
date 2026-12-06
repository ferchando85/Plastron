"""Construit le corpus des manuels (texte page par page) pour la recherche avec citations (étape 4).

Les PDF ne sont jamais versionnés : ils sont téléchargés depuis les adresses publiques de
data/sources_manuels.csv (ou pris dans un dossier local) et contrôlés par SHA-256 avant usage.

  python scripts/construire_corpus.py --sortie <dossier> [--pdfs <dossier de PDF déjà téléchargés>]

Sortie : <dossier>/pages.jsonl (une ligne par page : doc_id, tm, page, page_tm, texte).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    from maintelien.ingest import pages_pdf

    a = argparse.ArgumentParser()
    a.add_argument("--sortie", type=Path, required=True)
    a.add_argument("--pdfs", type=Path, help="dossier contenant <id>.pdf (sinon téléchargement)")
    args = a.parse_args()
    args.sortie.mkdir(parents=True, exist_ok=True)
    n = 0
    with (args.sortie / "pages.jsonl").open("w", encoding="utf-8") as f:
        for src in csv.DictReader((RACINE / "data" / "sources_manuels.csv").open(encoding="utf-8")):
            pdf = (args.pdfs or args.sortie) / f"{src['id']}.pdf"
            if not pdf.is_file():
                print(f"téléchargement de {src['id']}…")
                urllib.request.urlretrieve(src["url"], pdf)
            if sha256(pdf) != src["sha256"]:
                raise SystemExit(f"{src['id']} : empreinte SHA-256 différente, refus")
            for p in pages_pdf(pdf, src["id"]):
                if p.texte.strip():
                    f.write(json.dumps({"doc_id": p.doc_id, "tm": src["tm"], "page": p.page, "page_tm": p.page_tm,
                                        "texte": p.texte}, ensure_ascii=False) + "\n")
                    n += 1
    print(f"{n} pages écrites dans {args.sortie / 'pages.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
