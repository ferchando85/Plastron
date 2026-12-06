"""Encodeur ONNX local (sauté si le fichier n'a pas été téléchargé, comme en CI)."""
import io
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from plastron.vision.embeddings import Encodeur

ONNX = Path(os.environ.get("PLASTRON_MODELES", "modeles")) / "vision" / "dinov2_small.onnx"


def jpeg(couleur):
    t = io.BytesIO()
    Image.new("RGB", (320, 240), couleur).save(t, "JPEG")
    return t.getvalue()


@pytest.mark.skipif(not ONNX.is_file(), reason="encodeur ONNX absent")
def test_vecteur_normalise_et_stable():
    enc = Encodeur(ONNX, "dinov2_small")
    a, b = enc.encoder(jpeg((200, 30, 30))), enc.encoder(jpeg((200, 30, 30)))
    assert a.shape == (384,) and abs(np.linalg.norm(a) - 1) < 1e-4 and np.allclose(a, b)
