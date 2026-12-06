import json

import pytest
from plastron import protocole as P


def test_aller_retour_audio_out():
    pcm = bytes(range(10))
    trame = P.decoder_binaire(P.encoder_audio_out(pcm, 22050))
    assert trame.type == P.AUDIO_OUT
    assert P.decoder_audio_out(trame.charge) == (22050, pcm)


def test_types_binaires_inconnus_refuses():
    with pytest.raises(ValueError):
        P.decoder_binaire(b"\x7f123")
    with pytest.raises(ValueError):
        P.decoder_binaire(b"")
    with pytest.raises(ValueError):
        P.encoder_binaire(0x55, b"")


def test_evenements():
    assert P.decoder_texte('{"type":"evenement","nom":"fin_parole"}')["nom"] == "fin_parole"
    with pytest.raises(ValueError):
        P.decoder_texte('{"type":"evenement","nom":"ouvre_tout"}')
    with pytest.raises(ValueError):
        P.decoder_texte('{"nom":"x"}')


def test_version_dans_les_messages():
    assert json.loads(P.encoder_texte("etat", etat="pret"))["version"] == P.VERSION
