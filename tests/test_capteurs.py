"""Greffons de capteurs : contrat, trame GATT, capteur SIMULÉ et annonce (phrases fixes, jamais générées)."""
import base64
import io
import json

import pytest
import segno
from fastapi.testclient import TestClient
from PIL import Image
from plastron import protocole as P
from plastron.app import Moteurs, creer_app
from plastron.capteurs import ble
from plastron.capteurs.annonce import annoncer, reperes_vus
from plastron.capteurs.base import Mesure
from plastron.capteurs.ultrason_simule import ANOMALIES, NOMINALE_MM, REPERES, UltrasonSimule
from plastron.config import Config
from plastron.llm import LLMFactice
from plastron.voix.tts import SynthetiseurFactice


def capteur(n=1):
    c = UltrasonSimule()
    c.connecter()
    c.positionner(n)
    return c


def test_capteur_simule_se_declare_simule():
    c = capteur()
    assert c.simule and "SIMULÉ" in c.decrire()
    assert all(capteur(n).lire().simulee for n in REPERES)


def test_scenario_anomalies_et_nominales():
    for n in REPERES:
        m = capteur(n).lire()
        attendu = ANOMALIES.get(n, NOMINALE_MM)
        assert abs(m.valeur - attendu) < 0.3
        assert m.details["indication"] == (n in ANOMALIES)


def test_reproductible_avec_la_meme_graine():
    assert [capteur(n).lire().valeur for n in REPERES] == [capteur(n).lire().valeur for n in REPERES]


def test_lecture_sans_connexion_refusee():
    with pytest.raises(RuntimeError):
        UltrasonSimule().lire()
    with pytest.raises(ValueError):
        capteur().positionner(11)


def test_trame_gatt_aller_retour():
    m = capteur(3).lire()
    trame = ble.encoder(m, 513)
    assert len(trame) == ble.TAILLE == 12
    seq, d = ble.decoder(trame, 0.0)
    assert seq == 513 and d.simulee and d.details == {"repere": 3, "indication": True}
    assert abs(d.valeur - m.valeur) < 1e-3


@pytest.mark.parametrize("trame", [b"", b"\x01" * 11, b"\x02" + b"\x00" * 11, b"\x01\x00" + b"\x00" * 8 + b"\x07\x00"])
def test_trame_invalide_refusee(trame):
    with pytest.raises(ValueError):
        ble.decoder(trame, 0.0)


def test_annonce_dit_toujours_simulee():
    for lg, mot in (("fr", "simulée"), ("es", "simulada"), ("en", "simulated")):
        s = annoncer(capteur(7).lire(), [7], lg)
        assert mot in s.texte.lower() and s.origine == "fixe" and s.meta["simulee"]
        assert s.meta["association"] == "vue"


def test_annonce_mesure_reelle_ne_dit_pas_simulee():
    s = annoncer(Mesure(11.2, "mm", 0.0, "bonne", False, {"repere": 2}), [2], "fr")
    assert "simulée" not in s.texte and "Lecture du capteur" in s.texte


def test_repere_non_vu_signalee():
    s = annoncer(capteur(3).lire(), [4], "fr")
    assert s.meta["association"] == "non_vue" and "point de mesure 3" in s.texte and "ne vois pas" in s.texte


def test_lecture_absente():
    s = annoncer(Mesure(0.0, "mm", 0.0, "absente", True, {"repere": 1}), None, "es")
    assert "ninguna lectura" in s.texte


def image_qr(texte):
    fond = Image.new("RGB", (640, 480), (120, 118, 110))
    t = io.BytesIO()
    segno.make(texte, error="m").save(t, kind="png", scale=8, border=3)
    fond.paste(Image.open(io.BytesIO(t.getvalue())).convert("RGB"), (210, 130))
    t = io.BytesIO()
    fond.save(t, "JPEG", quality=85)
    return t.getvalue()


def test_reperes_vus_par_qr():
    pytest.importorskip("zxingcpp")
    assert reperes_vus(image_qr("REPERE-07")) == [7]
    assert reperes_vus(image_qr("PLASTRON:GEN-01")) == []


def test_evenement_capteur_par_websocket():
    pytest.importorskip("zxingcpp")
    m = Moteurs(Config(), stt=object(), tts=SynthetiseurFactice(), llm=LLMFactice("—"))
    with TestClient(creer_app(m)).websocket_connect("/ws") as ws:
        ws.send_bytes(P.encoder_binaire(P.IMAGE, image_qr("REPERE-03")))
        trame = base64.b64encode(ble.encoder(capteur(3).lire(), 1)).decode()
        ws.send_text(json.dumps({"type": "evenement", "nom": "capteur", "trame": trame}))
        d = json.loads(ws.receive_text())
        assert d["type"] == "sortie" and d["genre"] == "capteur"
        assert d["meta"]["association"] == "vue" and d["meta"]["indication"] and "simulée" in d["texte"]
        ws.send_text(json.dumps({"type": "evenement", "nom": "capteur", "trame": "AAAA"}))
        while True:
            msg = ws.receive()
            if msg.get("text") and json.loads(msg["text"])["type"] == "erreur":
                break
