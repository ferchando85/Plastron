"""Identification visuelle par similarité : encodeur d'images ONNX (DINOv2 ou SigLIP 2) + index de références.

Aucun entraînement : chaque équipement a quelques photos de référence ; une image est comparée à
toutes (similarité cosinus) et le meilleur score par équipement est retenu.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from plastron.vision.images import ouvrir, preparer

PRETRAITEMENT = {
    "dinov2_small": {"taille": 224, "moyenne": (0.485, 0.456, 0.406), "ecart": (0.229, 0.224, 0.225), "recadrer": True},
    "siglip2_base": {"taille": 224, "moyenne": (0.5, 0.5, 0.5), "ecart": (0.5, 0.5, 0.5), "recadrer": False},
}


class Encodeur:
    def __init__(self, chemin_onnx: Path, nom: str, fils: int = 4):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = fils
        self.session = ort.InferenceSession(str(chemin_onnx), options, providers=["CPUExecutionProvider"])
        self.nom, self.p = nom, PRETRAITEMENT[nom]

    def encoder(self, jpeg: bytes) -> np.ndarray:
        x = preparer(ouvrir(jpeg), self.p["taille"], self.p["moyenne"], self.p["ecart"], self.p["recadrer"])
        v = self.session.run(None, {"pixels": x})[0][0]
        return v / (np.linalg.norm(v) + 1e-9)


@dataclass
class IndexVisuel:
    vecteurs: np.ndarray        # n × d, normalisés
    etiquettes: list[str]       # machine_id de chaque référence

    def classer(self, v: np.ndarray) -> list[tuple[str, float]]:
        scores = self.vecteurs @ v
        meilleurs: dict[str, float] = {}
        for etiquette, s in zip(self.etiquettes, scores, strict=True):
            meilleurs[etiquette] = max(meilleurs.get(etiquette, -1.0), float(s))
        return sorted(meilleurs.items(), key=lambda x: -x[1])

    def sauver(self, chemin: Path) -> None:
        np.save(chemin.with_suffix(".npy"), self.vecteurs)
        chemin.with_suffix(".json").write_text(json.dumps(self.etiquettes))

    @classmethod
    def charger(cls, chemin: Path) -> IndexVisuel:
        return cls(np.load(chemin.with_suffix(".npy")), json.loads(chemin.with_suffix(".json").read_text()))
