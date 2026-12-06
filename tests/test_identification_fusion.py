"""Identification en cascade : QR > plaque > visuel > parole, abstention sinon."""
import io
import json

import numpy as np
import pytest
import segno
from PIL import Image
from plastron.llm import LLMFactice
from plastron.outils.identification import IdentifieurCascade, Seuils, charger_plaques
from plastron.vision.embeddings import IndexVisuel
from plastron.vision.plaque import LecturePlaque, correspondre


def jpeg_qr(texte: str | None, cote: int = 480) -> bytes:
    fond = Image.new("RGB", (cote, cote), (200, 190, 170))
    if texte:
        tampon = io.BytesIO()
        segno.make(texte, error="m").save(tampon, kind="png", scale=8, border=4)
        qr = Image.open(io.BytesIO(tampon.getvalue())).convert("RGB")
        fond.paste(qr, ((cote - qr.width) // 2, (cote - qr.height) // 2))
    sortie = io.BytesIO()
    fond.save(sortie, "JPEG", quality=90)
    return sortie.getvalue()


class EncodeurFactice:
    """Encode l'image en un vecteur fixe choisi par le test."""

    def __init__(self, v):
        self.v = np.asarray(v, np.float32) / np.linalg.norm(v)

    def encoder(self, jpeg):
        return self.v


INDEX = IndexVisuel(np.eye(3, dtype=np.float32), ["GEN-01", "GEN-02", "EXC-01"])


def cascade(**kw):
    return IdentifieurCascade(plaques=charger_plaques(), **kw)


def test_qr_lu_donne_certain():
    r = cascade().identifier([jpeg_qr("PLASTRON:EXC-01")])
    assert r.statut == "certain" and r.machine_id == "EXC-01" and r.candidats[0].voie == "qr"


def test_qr_inconnu_du_registre_ignore():
    r = cascade().identifier([jpeg_qr("PLASTRON:ZZZ-99")])
    assert r.statut == "inconnu"


def test_qr_prime_sur_la_parole():
    r = cascade().identifier([jpeg_qr("PLASTRON:GEN-02")], "génératrice 1")
    assert r.machine_id == "GEN-02"


def test_plaque_numero_serie():
    llm = LLMFactice(json.dumps({"fabricant": "X", "modele": "MEP-806A", "numero_serie": "FX-60-000243"}))
    r = cascade(llm=llm).identifier([jpeg_qr(None)])
    assert r.machine_id == "GEN-02" and r.details["regle"] == "numero_serie"


def test_plaque_modele_seul_est_ambigu_puis_parole_departage():
    llm = LLMFactice(json.dumps({"modele": "MEP-806A", "numero_serie": ""}))
    r = cascade(llm=llm).identifier([jpeg_qr(None)])
    assert r.statut == "ambigu" and {c.machine_id for c in r.candidats} == {"GEN-01", "GEN-02"}
    r = cascade(llm=llm).identifier([jpeg_qr(None)], "c'est la génératrice 2")
    assert r.machine_id == "GEN-02" and r.details["departage"] == "parole"


def test_parole_ne_contredit_pas_l_image():
    llm = LLMFactice(json.dumps({"modele": "MEP-806A"}))
    r = cascade(llm=llm).identifier([jpeg_qr(None)], "la pelle hydraulique")
    assert r.statut == "ambigu"


def test_plaque_illisible_passe_au_visuel():
    llm = LLMFactice("{}")
    r = cascade(llm=llm, encodeur=EncodeurFactice([0, 0, 1]), index=INDEX).identifier([jpeg_qr(None)])
    assert r.machine_id == "EXC-01" and r.candidats[0].voie == "visuel"


def test_visuel_marge_faible_ambigu():
    r = cascade(encodeur=EncodeurFactice([1, 0.98, 0]), index=INDEX).identifier([jpeg_qr(None)])
    assert r.statut == "ambigu" and r.details["visuel_motif"] == "marge_faible"


def test_visuel_sous_le_seuil_abstention():
    r = cascade(encodeur=EncodeurFactice([1, 1, 1]), index=INDEX,
                seuils=Seuils(visuel_min=0.9)).identifier([jpeg_qr(None)])
    assert r.statut == "inconnu" and r.details["visuel_motif"] == "sous_le_seuil"


def test_rien_ne_correspond_abstention():
    assert cascade().identifier([jpeg_qr(None)]).statut == "inconnu"


@pytest.mark.parametrize("texte,attendu", [
    ("Asset GEN-01", (["GEN-01"], "identifiant")),
    ("S/N FX 60 000117", (["GEN-01"], "numero_serie")),
    ("Model 230 LCR", (["EXC-01"], "modele")),
    ("Model XYZ-500", ([], "")),
])
def test_correspondre(texte, attendu):
    assert correspondre(LecturePlaque(texte, {}), charger_plaques()) == attendu
