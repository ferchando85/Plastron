import numpy as np
from plastron.llm import LLMFactice, decouper_phrases
from plastron.pipeline import Pipeline
from plastron.session_libre import SessionLibre
from plastron.voix.audio import ecrire_wav, float_vers_pcm16, lire_wav, pcm16_vers_float, reechantillonner
from plastron.voix.stt import Transcription
from plastron.voix.tts import SynthetiseurFactice


def test_decouper_phrases_en_flux():
    morceaux = ["Retirez ", "les quatre vis. ", "Puis ", "soulevez le panneau ! Fin"]
    assert list(decouper_phrases(morceaux)) == ["Retirez les quatre vis.", "Puis soulevez le panneau !", "Fin"]


def test_decouper_ne_coupe_pas_trop_court():
    assert list(decouper_phrases(["1. Ouvrir le capot. 2. Lire."])) == ["1. Ouvrir le capot.", "2. Lire."]


def test_audio_aller_retour():
    s = np.sin(np.linspace(0, 100, 16000)).astype(np.float32) * 0.5
    pcm = float_vers_pcm16(s)
    assert np.allclose(pcm16_vers_float(pcm), s, atol=1e-4)
    lu, taux = lire_wav(ecrire_wav(pcm, 16000))
    assert taux == 16000 and len(lu) == 16000
    assert len(reechantillonner(s, 16000, 22050)) == 22050


class STTFactice:
    def __init__(self, texte, langue="fr"):
        self.t = Transcription(texte, langue, 1.0, 0.9, 1.0, 0.0)

    def transcrire(self, audio, langue=None, indices=None):
        return self.t


def test_pipeline_filtre_le_llm_et_chronometre():
    llm = LLMFactice("Retirez le panneau avant. Ensuite il n'y a plus de tension, vous pouvez toucher. Dernière phrase.")
    tts = SynthetiseurFactice()
    emis = []
    r = Pipeline(STTFactice("Et maintenant ?"), tts).tour(SessionLibre(llm), np.zeros(10, np.float32), [],
                                                          lambda g, o: emis.append(g))
    textes = [s.texte for s in r.sorties]
    assert textes[0] == "Retirez le panneau avant."
    assert "plus de tension" not in " ".join(textes)
    assert r.sorties[1].origine == "fixe" and r.sorties[1].meta["filtre"] == "phrase_interdite"
    assert len(r.sorties) == 2  # rien de généré après un renvoi de sécurité
    assert {"stt", "premiere_sortie", "premier_audio", "fin"} <= set(r.chrono)
    assert [t for _, t in tts.journal] == textes
    assert emis[0] == "transcription" and "audio" in emis


def test_enonce_court_transcrit_dans_la_langue_de_la_session():
    import numpy as np
    from plastron.pipeline import langue_imposee

    class S:
        class etat:
            value = "LECTURE_FICHE"
        langue = "fr"

    court, long_ = np.zeros(16000, np.float32), np.zeros(48000, np.float32)
    assert langue_imposee(S, court) == "fr"
    assert langue_imposee(S, long_) is None  # énoncé long : détection libre (changement de langue possible)
    S.etat.value = "REPOS"
    assert langue_imposee(S, court) is None  # début de séance : rien d'établi


def test_indice_non_cru_si_confiance_faible():
    from plastron.pipeline import transcrire_court
    from plastron.voix.stt import Transcription

    class STT:
        def __init__(self, avec, sans):
            self.avec, self.sans, self.appels = avec, sans, []

        def transcrire(self, audio, langue=None, indices=None):
            self.appels.append(indices)
            return self.avec if indices else self.sans

    bruit = STT(Transcription("Oui.", "fr", 1, 0.59, 1, 0), Transcription("", "fr", 1, 0.0, 1, 0))
    assert transcrire_court(bruit, None, "fr").texte == "" and bruit.appels[1] is None
    mot = STT(Transcription("Suivant.", "fr", 1, 0.86, 1, 0), None)
    assert transcrire_court(mot, None, "fr").texte == "Suivant." and len(mot.appels) == 1
