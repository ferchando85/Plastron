import json

from fastapi.testclient import TestClient
from plastron import protocole as P
from plastron.app import Moteurs, creer_app
from plastron.config import Config
from plastron.llm import LLMFactice
from plastron.voix.stt import Transcription
from plastron.voix.tts import SynthetiseurFactice


class STTFactice:
    def transcrire(self, audio, langue=None, indices=None):
        return Transcription(f"{len(audio)} échantillons", "fr", 1.0, 0.9, len(audio) / 16000, 0.0)


def client():
    m = Moteurs(Config(), stt=STTFactice(), tts=SynthetiseurFactice(), llm=LLMFactice("Bonjour technicien."))
    return TestClient(creer_app(m))


def test_sante():
    assert client().get("/sante").json()["etat"] == "ok"


def test_tour_complet_par_websocket():
    with client().websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "evenement", "nom": "bonjour"}))
        assert json.loads(ws.receive_text())["etat"] == "pret"
        ws.send_text(json.dumps({"type": "evenement", "nom": "debut_parole"}))
        ws.send_bytes(P.encoder_binaire(P.AUDIO, b"\x00\x00" * 320))
        ws.send_bytes(P.encoder_binaire(P.AUDIO, b"\x00\x00" * 320))
        ws.send_text(json.dumps({"type": "evenement", "nom": "fin_parole"}))
        recus = []
        while True:
            m = ws.receive()
            if m.get("text"):
                d = json.loads(m["text"])
                recus.append(d["type"])
                if d["type"] == "transcription":
                    assert d["texte"] == "640 échantillons"
                if d["type"] == "fin_tour":
                    break
            else:
                assert P.decoder_binaire(m["bytes"]).type == P.AUDIO_OUT
                recus.append("audio")
        assert recus[0] == "transcription" and "sortie" in recus and "audio" in recus
