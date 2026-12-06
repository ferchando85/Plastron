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


COURT_S = 2.0  # en deçà, la détection de langue de Whisper n'est pas fiable (« Oui. » pris pour de l'anglais)


# Mots de navigation attendus, donnés à la reconnaissance comme indices pour les énoncés courts. Les confirmations
# de cadenassage (« c'est fait »…) n'y sont volontairement pas : un indice peut faire « entendre » un mot dans du
# bruit (mesuré : resultats/voix/mots_courts.json), d'où le second passage de transcrire_court.
MOTS_COURTS = {"fr": "Oui. Non. Suivant. Répète.", "es": "Sí. No. Siguiente. Repite.", "en": "Yes. No. Next. Repeat."}


SEUIL_INDICES = 0.7  # mesuré : vrais mots ≥ 0,81, bruit « entendu » grâce aux indices ≤ 0,60


def transcrire_court(stt, audio, langue: str):
    """Énoncé court : d'abord avec les indices ; si la confiance reste sous SEUIL_INDICES, l'indice n'est pas cru
    et l'on retranscrit sans indice (le bruit redevient du texte vide ou sans commande)."""
    t = stt.transcrire(audio, langue, indices=MOTS_COURTS.get(langue))
    if t.confiance < SEUIL_INDICES:
        t = stt.transcrire(audio, langue)
    return t


def langue_imposee(session, audio) -> str | None:
    """Langue imposée à la reconnaissance vocale : celle de la session en cours pour un énoncé court.

    Trouvé pendant l'enregistrement de la démonstration : « Oui. » et « Suivant. », très courts, étaient détectés
    en anglais (« See you later. »), et la session passait à l'anglais. Un énoncé long garde la détection libre,
    pour qu'un technicien puisse changer de langue en cours de séance."""
    etat = getattr(getattr(session, "etat", None), "value", "REPOS")
    if etat == "REPOS" or len(audio) / 16000 >= COURT_S:
        return None
    return getattr(session, "langue", None)


class Pipeline:
    def __init__(self, stt, tts):
        self.stt = stt
        self.tts = tts

    def tour(self, session, audio: np.ndarray, images: list[bytes], emettre: Callable[[str, object], None],
             chrono: Chrono | None = None, transcription: Transcription | None = None) -> ResultatTour:
        """`emettre(genre, objet)` : genre « transcription », « sortie » ou « audio » (Morceau)."""
        chrono = chrono or Chrono()
        if transcription is None:
            langue = langue_imposee(session, audio)
            if langue:  # énoncé court en cours de séance : la langue de la session et les mots de commande attendus
                transcription = transcrire_court(self.stt, audio, langue)
            else:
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

    def dire(self, sortie, emettre: Callable[[str, object], None]) -> None:
        """Une sortie hors tour de parole (lecture de capteur) : affichée, puis dite."""
        emettre("sortie", sortie)
        if sortie.dire and sortie.texte.strip():
            for morceau in self.tts.flux(sortie.texte, sortie.langue):
                emettre("audio", morceau)

    def observer(self, session, jpeg: bytes, emettre: Callable[[str, object], None]) -> list:
        """Mode continu : une image, sans parole. Les éventuelles propositions sont dites comme les autres sorties."""
        sorties = []
        for sortie in session.observer(jpeg) or []:
            sorties.append(sortie)
            emettre("sortie", sortie)
            if sortie.dire and sortie.texte.strip():
                for morceau in self.tts.flux(sortie.texte, sortie.langue):
                    emettre("audio", morceau)
        return sorties
