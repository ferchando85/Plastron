"""Outils audio sans dépendance lourde : conversion PCM 16 bits, rééchantillonnage, WAV."""
from __future__ import annotations

import io
import wave

import numpy as np

TAUX_ENTREE = 16_000  # Hz : l'appareil envoie du PCM 16 bits mono à 16 kHz


def pcm16_vers_float(octets: bytes) -> np.ndarray:
    return np.frombuffer(octets, dtype="<i2").astype(np.float32) / 32768.0


def float_vers_pcm16(signal: np.ndarray) -> bytes:
    return (np.clip(signal, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def reechantillonner(signal: np.ndarray, taux_source: int, taux_cible: int) -> np.ndarray:
    """Interpolation linéaire : suffisante pour la reconnaissance vocale, sans dépendance."""
    if taux_source == taux_cible or len(signal) == 0:
        return signal.astype(np.float32)
    n = int(round(len(signal) * taux_cible / taux_source))
    x = np.linspace(0, len(signal) - 1, n)
    return np.interp(x, np.arange(len(signal)), signal).astype(np.float32)


def lire_wav(chemin_ou_octets) -> tuple[np.ndarray, int]:
    source = io.BytesIO(chemin_ou_octets) if isinstance(chemin_ou_octets, bytes | bytearray) else chemin_ou_octets
    with wave.open(source, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("WAV 16 bits attendu")
        donnees = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            donnees = donnees.reshape(-1, w.getnchannels()).mean(axis=1)
        return donnees, w.getframerate()


def ecrire_wav(pcm16: bytes, taux: int) -> bytes:
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taux)
        w.writeframes(pcm16)
    return tampon.getvalue()
