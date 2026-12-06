"""Synthèse vocale avec Piper (FR, ES, EN), sur processeur.

Règle 8 du PLAN : pour une fiche de cadenassage, le texte remis au synthétiseur est, octet
par octet, le texte du YAML. Chaque appel est donc consigné dans `self.journal` (texte exact
reçu), que les tests de sécurité inspectent. Ce module ne modifie jamais le texte reçu.
"""
from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

VOIX_DEFAUT = {"fr": "fr_FR-siwis-medium", "es": "es_ES-davefx-medium", "en": "en_US-lessac-medium"}


@dataclass
class Morceau:
    pcm16: bytes
    taux: int


@dataclass
class Synthetiseur:
    dossier: Path
    voix: dict[str, str] = field(default_factory=lambda: dict(VOIX_DEFAUT))
    journal: list[tuple[str, str]] = field(default_factory=list)  # (langue, texte exact reçu)

    def __post_init__(self):
        from piper_tts import PiperVoice

        self._voix = {lang: PiperVoice.load(str(Path(self.dossier) / f"{nom}.onnx")) for lang, nom in self.voix.items()}

    def flux(self, texte: str, langue: str) -> Iterator[Morceau]:
        self.journal.append((langue, texte))
        voix = self._voix.get(langue) or self._voix["fr"]
        for morceau in voix.synthesize(texte):
            yield Morceau(morceau.audio_int16_bytes, morceau.sample_rate)

    def synthetiser(self, texte: str, langue: str) -> tuple[Morceau, float]:
        t0 = time.perf_counter()
        morceaux = list(self.flux(texte, langue))
        taux = morceaux[0].taux if morceaux else 22050
        return Morceau(b"".join(m.pcm16 for m in morceaux), taux), time.perf_counter() - t0


class SynthetiseurFactice:
    """Remplaçant sans modèle pour les tests : journalise le texte reçu et rend un silence."""

    def __init__(self):
        self.journal: list[tuple[str, str]] = []

    def flux(self, texte: str, langue: str) -> Iterator[Morceau]:
        self.journal.append((langue, texte))
        yield Morceau(b"\x00\x00" * 160, 16000)

    def synthetiser(self, texte: str, langue: str) -> tuple[Morceau, float]:
        return next(iter(self.flux(texte, langue))), 0.0
