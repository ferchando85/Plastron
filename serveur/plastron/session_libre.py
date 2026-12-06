"""Session de l'étape 1 : questions-réponses libres, sans caméra ni fiche (remplacée à l'étape 2)."""
from __future__ import annotations

from plastron.conversation import repondre_librement


class SessionLibre:
    def __init__(self, llm, max_historique: int = 6):
        self.llm = llm
        self.historique: list[dict] = []
        self.max_historique = max_historique

    def traiter(self, transcription, images):
        dites = []
        for sortie in repondre_librement(self.llm, transcription.texte, transcription.langue, self.historique):
            dites.append(sortie.texte)
            yield sortie
        self.historique += [{"role": "user", "content": transcription.texte},
                            {"role": "assistant", "content": " ".join(dites)}]
        self.historique = self.historique[-self.max_historique:]
