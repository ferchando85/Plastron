"""Reconnaissance vocale avec faster-whisper, limitée aux trois langues de Plastron (FR, ES, EN).

La langue est d'abord détectée parmi fr/es/en seulement, puis le texte est transcrit dans cette
langue. La confiance rendue sert aux confirmations de sécurité (PLAN, règle 11) : une
confirmation douteuse fait répéter la question au lieu d'être interprétée.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

import numpy as np

LANGUES = ("fr", "es", "en")


@dataclass(frozen=True)
class Transcription:
    texte: str
    langue: str
    proba_langue: float
    confiance: float  # moyenne géométrique des probabilités des jetons, entre 0 et 1
    duree_audio_s: float
    duree_calcul_s: float


class Reconnaisseur:
    def __init__(self, modele: str = "small", dossier: str | None = None, fils: int = 8):
        from faster_whisper import WhisperModel

        self.modele = WhisperModel(modele, device="cpu", compute_type="int8", cpu_threads=fils,
                                   download_root=dossier)
        self.nom = modele

    def detecter_langue(self, audio: np.ndarray) -> tuple[str, float]:
        _, _, probas = self.modele.detect_language(audio)
        permises = [(lang, p) for lang, p in probas if lang in LANGUES]
        total = sum(p for _, p in permises) or 1.0
        lang, p = max(permises, key=lambda x: x[1]) if permises else ("fr", 0.0)
        return lang, p / total

    def transcrire(self, audio: np.ndarray, langue: str | None = None, indices: str | None = None) -> Transcription:
        """`indices` : mots attendus (hotwords de faster-whisper), donnés seulement pour les énoncés courts."""
        t0 = time.perf_counter()
        proba = 1.0
        if langue is None:
            langue, proba = self.detecter_langue(audio)
        segments, _ = self.modele.transcribe(audio, language=langue, beam_size=1, without_timestamps=True,
                                             condition_on_previous_text=False, vad_filter=False,
                                             hotwords=indices)
        segments = list(segments)
        texte = " ".join(s.text.strip() for s in segments).strip()
        logprob = float(np.mean([s.avg_logprob for s in segments])) if segments else -10.0
        return Transcription(texte=texte, langue=langue, proba_langue=float(proba), confiance=math.exp(logprob),
                             duree_audio_s=len(audio) / 16000, duree_calcul_s=time.perf_counter() - t0)
