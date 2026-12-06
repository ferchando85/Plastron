"""Index vectoriel Qdrant : recherche exacte ou approchée (HNSW).

- Mode « exact » : parcours de tous les vecteurs (SearchParams(exact=True)).
- Mode « hnsw » : graphe HNSW avec des paramètres explicites (m=16,
  ef_construct=100, hnsw_ef=128).

Attention : le mode local de qdrant-client (« :memory: » ou un dossier) fait
toujours une recherche exhaustive, quel que soit le mode demandé. La
comparaison HNSW / exacte se fait donc contre un vrai serveur Qdrant
(scripts/bench_qdrant.py) ; le mode local sert aux tests et à l'évaluation.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

import numpy as np
from qdrant_client import QdrantClient, models

HNSW_M = 16
HNSW_EF_CONSTRUCT = 100
HNSW_EF = 128
MODES = ("exact", "hnsw")


class IndexVectoriel:
    def __init__(self, client: QdrantClient, collection: str, ids: Sequence[str], vecteurs: np.ndarray,
                 forcer_hnsw: bool = False, taille_lot: int = 512):
        """Crée (ou recrée) la collection et y verse les vecteurs (distance cosinus).

        forcer_hnsw : sur un serveur, construit le graphe HNSW même pour une petite
        collection (sinon Qdrant garde la recherche exhaustive sous ses seuils).
        """
        if len(ids) != len(vecteurs):
            raise ValueError("autant d'identifiants que de vecteurs")
        self.client, self.collection, self.ids = client, collection, list(ids)
        if client.collection_exists(collection):
            client.delete_collection(collection)
        client.create_collection(
            collection,
            vectors_config=models.VectorParams(size=vecteurs.shape[1], distance=models.Distance.COSINE),
            hnsw_config=models.HnswConfigDiff(m=HNSW_M, ef_construct=HNSW_EF_CONSTRUCT,
                                              full_scan_threshold=10 if forcer_hnsw else None),
            optimizers_config=models.OptimizersConfigDiff(indexing_threshold=10) if forcer_hnsw else None,
        )
        for debut in range(0, len(self.ids), taille_lot):
            fin = min(debut + taille_lot, len(self.ids))
            client.upsert(collection, points=models.Batch(
                ids=list(range(debut, fin)),
                vectors=vecteurs[debut:fin].astype(np.float32).tolist(),
            ), wait=True)

    def attendre_index(self, delai_s: float = 600) -> int:
        """Attend que tous les vecteurs soient indexés en HNSW (serveur seulement) ; renvoie leur nombre."""
        fin = time.monotonic() + delai_s
        while time.monotonic() < fin:
            info = self.client.get_collection(self.collection)
            if info.status == models.CollectionStatus.GREEN and (info.indexed_vectors_count or 0) >= len(self.ids):
                return info.indexed_vectors_count
            time.sleep(0.5)
        raise TimeoutError("index HNSW non construit à temps")

    @staticmethod
    def _parametres(mode: str) -> models.SearchParams:
        if mode not in MODES:
            raise ValueError(f"mode inconnu : {mode}")
        return models.SearchParams(exact=True) if mode == "exact" else models.SearchParams(hnsw_ef=HNSW_EF)

    def rechercher(self, vecteur: np.ndarray, k: int = 10, mode: str = "exact") -> list[tuple[str, float]]:
        res = self.client.query_points(self.collection, query=vecteur.astype(np.float32).tolist(), limit=k,
                                       search_params=self._parametres(mode)).points
        return [(self.ids[p.id], p.score) for p in res]

    def rechercher_lot(self, vecteurs: np.ndarray, k: int = 10, mode: str = "exact",
                       taille_lot: int = 64) -> list[list[tuple[str, float]]]:
        params = self._parametres(mode)
        sortie = []
        for debut in range(0, len(vecteurs), taille_lot):
            requetes = [models.QueryRequest(query=v.astype(np.float32).tolist(), limit=k, params=params)
                        for v in vecteurs[debut:debut + taille_lot]]
            for r in self.client.query_batch_points(self.collection, requests=requetes):
                sortie.append([(self.ids[p.id], p.score) for p in r.points])
        return sortie
