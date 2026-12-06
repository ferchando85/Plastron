"""Décodage et préparation d'images (JPEG reçus de l'appareil)."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps


def ouvrir(octets: bytes) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(io.BytesIO(octets))).convert("RGB")


def en_jpeg(image: Image.Image, qualite: int = 85, cote_max: int | None = None) -> bytes:
    if cote_max and max(image.size) > cote_max:
        image = image.copy()
        image.thumbnail((cote_max, cote_max))
    tampon = io.BytesIO()
    image.save(tampon, "JPEG", quality=qualite)
    return tampon.getvalue()


def preparer(image: Image.Image, taille: int, moyenne, ecart, recadrer: bool = True) -> np.ndarray:
    """Redimensionne (côté court), recadre au centre, normalise ; rend un tableau 1×3×taille×taille."""
    if recadrer:
        lg, h = image.size
        echelle = taille * 256 / 224 / min(lg, h)
        image = image.resize((max(taille, round(lg * echelle)), max(taille, round(h * echelle))), Image.BICUBIC)
        lg, h = image.size
        g, t = (lg - taille) // 2, (h - taille) // 2
        image = image.crop((g, t, g + taille, t + taille))
    else:
        image = image.resize((taille, taille), Image.BICUBIC)
    x = np.asarray(image, dtype=np.float32) / 255.0
    x = (x - np.array(moyenne, np.float32)) / np.array(ecart, np.float32)
    return x.transpose(2, 0, 1)[None]
