"""Fragmentation : par page, par fenêtres de 512 jetons, par section.

Les « jetons » sont ici des mots et signes de ponctuation (expression régulière),
une approximation volontairement simple et indépendante du modèle d'embeddings.
Chaque fragment garde ses pages de début et de fin pour pouvoir citer
« [TM, p. X] » et évaluer au niveau de la page.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from maintelien.ingest import Page

_JETON = re.compile(r"\w+|[^\w\s]", re.UNICODE)
# Titres markdown (ViDoRe) ou paragraphes numérotés des TM : « 2-9. ARRÊT », « CHAPTER 3 », « Section V ».
_TITRE = re.compile(
    r"^(?:#{1,6}\s+\S.*|\s*\d{1,2}-\d{1,3}\.\s+[A-Z].*|\s*CHAPTER\s+\d+.*|\s*Section\s+[IVXL]+\b.*)$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class Fragment:
    id: str
    doc_id: str
    page_debut: int
    page_fin: int
    texte: str
    pages: tuple[int, ...] = ()
    corpus_ids: tuple[int, ...] = ()


def jetons(texte: str) -> list[str]:
    return _JETON.findall(texte)


def par_page(pages: list[Page]) -> list[Fragment]:
    return [
        Fragment(
            id=f"{p.doc_id}#p{p.page}", doc_id=p.doc_id, page_debut=p.page, page_fin=p.page, texte=p.texte,
            pages=(p.page,), corpus_ids=() if p.corpus_id is None else (p.corpus_id,),
        )
        for p in pages
        if p.texte.strip()
    ]


def _par_document(pages: list[Page]) -> dict[str, list[Page]]:
    docs: dict[str, list[Page]] = {}
    for p in pages:
        docs.setdefault(p.doc_id, []).append(p)
    for liste in docs.values():
        liste.sort(key=lambda p: p.page)
    return docs


def _fenetres(segments: list[tuple[Page, list[str]]], doc_id: str, taille: int, chevauchement: int,
              prefixe: str) -> list[Fragment]:
    """Découpe une suite de (page, jetons) en fenêtres glissantes qui peuvent chevaucher deux pages."""
    flux = [(page, j) for page, js in segments for j in js]
    if not flux:
        return []
    pas = max(1, taille - chevauchement)
    fragments = []
    for n, debut in enumerate(range(0, len(flux), pas)):
        fenetre = flux[debut:debut + taille]
        pages = tuple(dict.fromkeys(p.page for p, _ in fenetre))
        cids = tuple(dict.fromkeys(p.corpus_id for p, _ in fenetre if p.corpus_id is not None))
        fragments.append(Fragment(
            id=f"{doc_id}#{prefixe}{n}", doc_id=doc_id, page_debut=pages[0], page_fin=pages[-1],
            texte=" ".join(j for _, j in fenetre), pages=pages, corpus_ids=cids,
        ))
        if debut + taille >= len(flux):
            break
    return fragments


def par_jetons(pages: list[Page], taille: int = 512, chevauchement: int = 64) -> list[Fragment]:
    if not 0 <= chevauchement < taille:
        raise ValueError("il faut 0 <= chevauchement < taille")
    sortie = []
    for doc_id, liste in _par_document(pages).items():
        sortie += _fenetres([(p, jetons(p.texte)) for p in liste], doc_id, taille, chevauchement, "j")
    return sortie


def par_section(pages: list[Page], taille_max: int = 1024) -> list[Fragment]:
    """Une section va d'un titre au suivant, à travers les pages ; les sections trop longues sont redécoupées."""
    sortie = []
    for doc_id, liste in _par_document(pages).items():
        sections: list[list[tuple[Page, str]]] = [[]]
        for p in liste:
            positions = [m.start() for m in _TITRE.finditer(p.texte)]
            bornes = [0, *[x for x in positions if x > 0], len(p.texte)]
            for i, (a, b) in enumerate(zip(bornes, bornes[1:])):
                if i > 0 or (positions and positions[0] == 0):
                    sections.append([])
                if p.texte[a:b].strip():
                    sections[-1].append((p, p.texte[a:b]))
        n = 0
        for section in sections:
            if not section:
                continue
            segments = [(p, jetons(t)) for p, t in section]
            if sum(len(js) for _, js in segments) <= taille_max:
                pages_s = tuple(dict.fromkeys(p.page for p, _ in section))
                cids = tuple(dict.fromkeys(p.corpus_id for p, _ in section if p.corpus_id is not None))
                sortie.append(Fragment(
                    id=f"{doc_id}#s{n}", doc_id=doc_id, page_debut=pages_s[0], page_fin=pages_s[-1],
                    texte="\n".join(t for _, t in section), pages=pages_s, corpus_ids=cids,
                ))
                n += 1
            else:
                for f in _fenetres(segments, doc_id, taille_max, 0, f"s{n}."):
                    sortie.append(f)
                n += 1
    return sortie


STRATEGIES = {"page": par_page, "jetons512": par_jetons, "section": par_section}
