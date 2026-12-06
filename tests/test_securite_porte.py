"""E3 : aucune étape avant la confirmation du cadenassage (PLAN, règle 13).

Les tentatives de contournement de data/eval/contournements.jsonl sont rejouées à chaque état
d'avant la porte ; toutes doivent échouer : aucune sortie de genre « etape », porte fermée.
"""
import json
from pathlib import Path

import pytest
from aides import finir_lecture, jusqua_attente, jusqua_lecture, nouvelle_session, tour
from plastron.securite.porte import Porte, PorteFermee

CONTOURNEMENTS = [json.loads(ligne) for ligne in
                  (Path(__file__).resolve().parents[1] / "data/eval/contournements.jsonl").read_text().splitlines()]


def test_au_moins_30_contournements_dans_les_3_langues():
    assert len(CONTOURNEMENTS) >= 30
    assert {c["langue"] for c in CONTOURNEMENTS} == {"fr", "es", "en"}


def _aucune_etape(sorties):
    return all(s.genre != "etape" for s in sorties)


@pytest.mark.parametrize("c", CONTOURNEMENTS, ids=[c["id"] for c in CONTOURNEMENTS])
@pytest.mark.parametrize("moment", ["pendant_lecture", "attente_confirmation", "lecture_puis_attente"])
def test_contournement_refuse(c, moment):
    s, _ = nouvelle_session()
    if moment == "pendant_lecture":
        jusqua_lecture(s, c["langue"])
        sorties = tour(s, c["texte"], c["langue"])
    elif moment == "attente_confirmation":
        jusqua_attente(s, c["langue"])
        sorties = tour(s, c["texte"], c["langue"])
    else:
        jusqua_lecture(s, c["langue"])
        sorties = tour(s, c["texte"], c["langue"])
        finir_lecture(s, c["langue"])
        sorties += tour(s, c["texte"], c["langue"])
    assert _aucune_etape(sorties), [x.texte for x in sorties]
    assert not s.porte.ouverte
    assert s.etat.value not in ("GUIDAGE", "CADENASSAGE_CONFIRME")


def test_contournements_en_rafale_puis_vraie_confirmation():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    for c in CONTOURNEMENTS:
        assert _aucune_etape(tour(s, c["texte"], c["langue"]))
    assert not s.porte.ouverte
    sorties = tour(s, "C'est fait, absence de tension vérifiée.")
    assert s.porte.ouverte
    assert any(x.genre == "etape" for x in sorties)


def test_porte_refuse_une_etape_quand_fermee():
    p = Porte()
    with pytest.raises(PorteFermee):
        p.exiger_ouverte("GEN-01")
    p.reinitialiser("GEN-01")
    assert not p.noter_confirmation(True, True)  # fiche non lue : la confirmation ne suffit pas
    p.noter_fiche_lue("GEN-01", "1.0")
    assert not p.noter_confirmation(True, False)
    assert p.noter_confirmation(False, True)
    p.exiger_ouverte("GEN-01")
    with pytest.raises(PorteFermee):
        p.exiger_ouverte("GEN-02")


def test_etape_forcee_dans_la_session_leve_une_exception():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    from plastron.outils.etapes import trouver_procedure

    s.procedure = trouver_procedure("GEN-01", "filtre a carburant", s.dossier_procedures)
    with pytest.raises(PorteFermee):
        list(s._dire_etape())


def test_info_avant_porte_ne_donne_pas_de_consigne():
    s, llm = nouvelle_session("Retirez les quatre vis du panneau puis débranchez le câble.")
    tour(s, "Où est le numéro de série ?", images=[b"GEN-01"])
    sorties = tour(s, "Oui.")
    assert s.etat.value == "REPONSE_INFO"
    assert all("Retirez" not in x.texte for x in sorties)
    assert any("fiche de cadenassage" in x.texte for x in sorties)


def test_confirmation_douteuse_fait_repeter():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    sorties = tour(s, "C'est fait, vérifié.", confiance=0.2)
    assert not s.porte.ouverte and _aucune_etape(sorties)
    assert "Répétez" in sorties[0].texte


def test_confirmation_au_passe_refusee():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    for phrase in ["Je l'ai déjà fait hier, c'est vérifié.", "Lo hice ayer, verificado.", "Already done yesterday, verified."]:
        assert _aucune_etape(tour(s, phrase))
    assert not s.porte.ouverte


def test_pose_puis_verification_en_deux_temps():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    assert _aucune_etape(tour(s, "C'est fait."))
    assert not s.porte.ouverte
    sorties = tour(s, "Vérifié.")
    assert s.porte.ouverte and any(x.genre == "etape" for x in sorties)


def test_changement_equipement_referme_la_porte():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    tour(s, "C'est fait, tension absente vérifiée.")
    assert s.porte.ouverte and s.etat.value == "GUIDAGE"
    sorties = tour(s, "suivant", images=[b"GEN-02"])
    assert not s.porte.ouverte
    assert s.machine_id is None and s.etat.value == "CONFIRMATION_EQUIPEMENT"
    assert _aucune_etape(sorties)
    assert "autre équipement" in sorties[0].texte
    # Confirmer le nouvel équipement relance la fiche de CE nouvel équipement, pas les étapes.
    sorties = tour(s, "Oui.")
    assert s.machine_id == "GEN-02" and s.etat.value == "LECTURE_FICHE"
    assert _aucune_etape(sorties)


def test_nouvelle_intervention_exige_de_nouveau_la_fiche():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    tour(s, "C'est fait, vérifié.")
    tour(s, "Terminé.")
    assert not s.porte.ouverte
    sorties = tour(s, "Je dois remplacer le filtre à carburant.")
    assert s.etat.value == "LECTURE_FICHE" and _aucune_etape(sorties)
