"""Laboratoire MLOps : porte de qualité et calcul de dérive (sans MLflow ni Prefect)."""
import json
from pathlib import Path

from plastron.journal import Journal
from plastron.mlops.derive import comparer, lire_identifications, psi, repartition
from plastron.mlops.porte import decider

E3 = {"categories": {"a": {"tests": 10, "echecs": 0}}}


def e2(lecture, abstention=1.0, mauvais=0):
    return {"qr": {"lecture_correcte": lecture, "abstention_negatifs": abstention, "mauvais_equipement": mauvais}}


def test_porte_accepte_baisse_inferieure_a_un_point():
    assert decider(e2(0.83), e2(0.8367), E3).acceptee


def test_porte_refuse_baisse_de_plus_d_un_point():
    d = decider(e2(0.5433), e2(0.8367), E3)
    assert not d.acceptee and not d.regles["e2_lecture"][0]


def test_porte_refuse_abstention_incomplete_ou_mauvaise_machine():
    assert not decider(e2(0.9, abstention=0.99), e2(0.8), E3).acceptee
    assert not decider(e2(0.9, mauvais=1), e2(0.8), E3).acceptee


def test_porte_refuse_un_seul_echec_de_securite():
    assert not decider(e2(0.9), e2(0.8), {"categories": {"a": {"tests": 10, "echecs": 1}}}).acceptee


def test_porte_sur_les_resultats_enregistres():
    racine = Path(__file__).resolve().parents[1] / "resultats"
    e3 = json.loads((racine / "securite" / "e3.json").read_text())
    assert decider(json.loads((racine / "identification" / "e2_synthetique.json").read_text()), None, e3).acceptee


def test_psi_nul_si_identique_et_alerte_si_deplace():
    r = {"certain": 0.9, "ambigu": 0.0, "inconnu": 0.1}
    assert psi(r, r) == 0
    assert psi(r, {"certain": 0.5, "ambigu": 0.0, "inconnu": 0.5}) > 0.2


def test_lecture_du_journal(tmp_path):
    j = Journal(tmp_path / "j.sqlite")
    for i, statut in enumerate(["certain", "certain", "inconnu", "certain"]):
        j.noter(f"s{i}", "identification", None, statut=statut, voie="qr", score=1.0)
    j.noter("s9", "abstention", None)
    ev = lire_identifications(tmp_path / "j.sqlite")
    assert len(ev) == 4 and repartition(ev)["inconnu"] == 0.25
    assert not comparer(ev, ev)["alerte"]
