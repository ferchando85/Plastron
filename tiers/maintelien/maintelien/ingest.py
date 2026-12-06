"""Ingestion : texte par page, depuis un PDF (TM) ou depuis l'export texte de ViDoRe V3.

Chaque page garde son numéro physique dans le PDF (1 = première page) et,
pour les TM, le numéro imprimé quand on le repère en bas de page (« 2-9 »,
« A-3 »…). Les citations utilisent le numéro imprimé s'il existe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Numéros de page imprimés des TM : « 2-9 », « 4-43/4-44 », « A-3 », « FP-6 », « i », « iv ».
_MOTIF_PAGE_TM = re.compile(r"^\s*((?:[A-Z]{1,2}|\d{1,2})-\d{1,3}(?:\.\d+)?(?:/(?:[A-Z]{1,2}|\d{1,2})-\d{1,3})?|[ivxlc]{1,6})\s*$")


@dataclass(frozen=True)
class Page:
    doc_id: str
    page: int  # numéro physique, à partir de 1
    texte: str
    page_tm: str = ""  # numéro imprimé, s'il a été repéré
    corpus_id: int | None = None  # identifiant ViDoRe, pour l'évaluation

    @property
    def etiquette(self) -> str:
        return self.page_tm or str(self.page)


def numero_imprime(texte: str, lignes_bas: int = 4) -> str:
    """Cherche un numéro de page imprimé dans les dernières lignes non vides."""
    lignes = [l for l in texte.splitlines() if l.strip()]
    for ligne in reversed(lignes[-lignes_bas:]):
        m = _MOTIF_PAGE_TM.match(ligne)
        if m:
            return m.group(1)
    # Repli : le numéro est souvent seul en fin de dernière ligne (« ... 2-9 »).
    if lignes:
        m = re.search(r"(?:^|\s)((?:[A-Z]{1,2}|\d{1,2})-\d{1,3})\s*$", lignes[-1])
        if m:
            return m.group(1)
    return ""


def pages_pdf(chemin: Path, doc_id: str) -> list[Page]:
    import pymupdf

    with pymupdf.open(chemin) as doc:
        return [
            Page(doc_id=doc_id, page=i + 1, texte=(t := p.get_text()), page_tm=numero_imprime(t))
            for i, p in enumerate(doc)
        ]


def pages_vidore(chemin_corpus: Path) -> list[Page]:
    """Lit corpus_texte.parquet (export de scripts/download_vidore.py)."""
    import pandas as pd

    df = pd.read_parquet(chemin_corpus, columns=["corpus_id", "doc_id", "page_number_in_doc", "markdown"])
    return [
        Page(doc_id=r.doc_id, page=int(r.page_number_in_doc), texte=r.markdown or "", corpus_id=int(r.corpus_id))
        for r in df.itertuples(index=False)
    ]
