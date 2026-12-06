"""Un tour de parole : audio → reconnaissance → session → (filtres) → synthèse → appareil.

Le pipeline est synchrone et sans réseau : le serveur l'exécute dans un fil d'exécution et
transmet chaque sortie dès qu'elle est prête (`emettre`). Les horodatages servent à E1.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from plastron.sorties import Sortie
from plastron.voix.stt import Transcription


@dataclass
class Chrono:
    debut: float = field(default_factory=time.perf_counter)
    marques: dict[str, float] = field(default_factory=dict)

    def marquer(self, nom: str) -> None:
        self.marques.setdefault(nom, (time.perf_counter() - self.debut) * 1000)

    def ms(self) -> dict[str, float]:
        return {k: round(v, 1) for k, v in self.marques.items()}


@dataclass
class ResultatTour:
    transcription: Transcription | None
    sorties: list[Sortie]
    chrono: dict[str, float]


class Pipeline:
    def __init__(self, stt, tts):
        self.stt = stt
        self.tts = tts

    def tour(self, session, audio: np.ndarray, images: list[bytes], emettre: Callable[[str, object], None],
             chrono: Chrono | None = None, transcription: Transcription | None = None) -> ResultatTour:
        """`emettre(genre, objet)` : genre « transcription », « sortie » ou « audio » (Morceau)."""
        chrono = chrono or Chrono()
        if transcription is None:
            transcription = self.stt.transcrire(audio)
        chrono.marquer("stt")
        emettre("transcription", transcription)
        sorties = []
        for sortie in session.traiter(transcription, images):
            if not sorties:
                chrono.marquer("premiere_sortie")
            sorties.append(sortie)
            emettre("sortie", sortie)
            if sortie.dire and sortie.texte.strip():
                for morceau in self.tts.flux(sortie.texte, sortie.langue):
                    chrono.marquer("premier_audio")
                    emettre("audio", morceau)
        chrono.marquer("fin")
        return ResultatTour(transcription, sorties, chrono.ms())
