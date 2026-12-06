"""Index par mots-clés (BM25, bibliothèque bm25s) sur des fragments."""

from __future__ import annotations

import bm25s

from maintelien.chunking import Fragment

try:  # racinisation anglaise si PyStemmer est installé (les manuels sont en anglais)
    import Stemmer

    _RACINISEUR = Stemmer.Stemmer("english")
except ImportError:  # pragma: no cover
    _RACINISEUR = None


class IndexBM25:
    def __init__(self, fragments: list[Fragment], racinisation: bool = True):
        if not fragments:
            raise ValueError("aucun fragment à indexer")
        self.fragments = fragments
        self._racineur = _RACINISEUR if racinisation else None
        jetons = bm25s.tokenize([f.texte for f in fragments], stopwords="en", stemmer=self._racineur,
                                show_progress=False)
        self._modele = bm25s.BM25()
        self._modele.index(jetons, show_progress=False)

    def rechercher(self, requete: str, k: int = 10) -> list[tuple[Fragment, float]]:
        return self.rechercher_lot([requete], k)[0]

    def rechercher_lot(self, requetes: list[str], k: int = 10) -> list[list[tuple[Fragment, float]]]:
        k = min(k, len(self.fragments))
        q = bm25s.tokenize(requetes, stopwords="en", stemmer=self._racineur, return_ids=False, show_progress=False)
        q = [t if t else ["∅"] for t in q]  # une requête vide ne doit pas faire échouer le lot
        ids, scores = self._modele.retrieve(q, k=k, show_progress=False)
        return [
            [(self.fragments[i], float(s)) for i, s in zip(ligne_ids, ligne_scores) if s > 0]
            for ligne_ids, ligne_scores in zip(ids, scores)
        ]
