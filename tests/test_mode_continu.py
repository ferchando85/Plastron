"""Étape 5 : le mode continu propose d'avancer après N « oui » consécutifs, sans jamais avancer seul."""
import pytest
from aides import IdentifieurImages, finir_lecture, tour
from plastron.continu import SuiviEtape, Verdict, lire_verdict
from plastron.journal import Journal
from plastron.llm import LLMFactice
from plastron.outils.identification import charger_registre
from plastron.outils.repondeur import RepondeurLibre
from plastron.session import Session


class VerificateurFactice:
    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.appels = 0

    def verifier(self, jpeg, critere, langue="fr"):
        self.appels += 1
        return Verdict(self.reponses.pop(0) if self.reponses else "non", "", 0.0)


def session_en_guidage(reponses, n=3):
    v = VerificateurFactice(reponses)
    s = Session(identifieur=IdentifieurImages(), repondeur=RepondeurLibre(LLMFactice("x")), journal=Journal(),
                registre=charger_registre(), verificateur=v, n_consecutifs=n)
    tour(s, "Je dois faire l'entretien du filtre à air.", images=[b"GEN-01"])
    tour(s, "Oui.")
    finir_lecture(s)
    tour(s, "C'est fait, cadenas posé et tension absente vérifiée.")
    assert s.procedure.tache == "filtre_a_air" and s.etape == 0
    s.mode = "continu"
    return s, v


def observer(s, n):
    return [x for _ in range(n) for x in s.observer(b"img")]


def test_etape_de_securite_jamais_proposee():
    s, v = session_en_guidage(["oui"] * 10)
    assert observer(s, 5) == [] and v.appels == 0  # étape 1 : arrêt du groupe, securite: true


def test_proposition_apres_n_oui_puis_confirmation_vocale():
    s, v = session_en_guidage(["oui", "oui", "oui"])
    tour(s, "suivant")  # étape 2 (non sécuritaire)
    sorties = observer(s, 3)
    assert len(sorties) == 1 and sorties[0].genre == "question" and s.etape == 1  # proposé, pas avancé
    assert observer(s, 2) == []  # une seule proposition en attente
    sorties = tour(s, "Oui.")
    assert s.etape == 2 and any(x.genre == "etape" for x in sorties)


def test_non_ou_incertain_remet_a_zero():
    s, v = session_en_guidage(["oui", "oui", "incertain", "oui", "oui", "non"])
    tour(s, "suivant")
    assert observer(s, 6) == [] and s.etape == 1


def test_refus_de_la_proposition_redit_l_etape():
    s, v = session_en_guidage(["oui"] * 3)
    tour(s, "suivant")
    observer(s, 3)
    sorties = tour(s, "Non.")
    assert s.etape == 1 and s.proposition is None and any(x.genre == "etape" for x in sorties)


def test_oui_mal_entendu_n_avance_pas():
    s, v = session_en_guidage(["oui"] * 3)
    tour(s, "suivant")
    observer(s, 3)
    tour(s, "Oui.", confiance=0.2)
    assert s.etape == 1


def test_rien_en_mode_a_la_demande_ni_avant_cadenassage():
    s, v = session_en_guidage(["oui"] * 10)
    tour(s, "suivant")
    s.mode = "demande"
    assert observer(s, 5) == [] and v.appels == 0
    s2 = Session(identifieur=IdentifieurImages(), journal=Journal(), registre=charger_registre(),
                 verificateur=VerificateurFactice(["oui"] * 10))
    s2.mode = "continu"
    tour(s2, "Je dois faire l'entretien du filtre à air.", images=[b"GEN-01"])
    assert observer(s2, 5) == []


def test_suivi():
    suivi = SuiviEtape(2)
    assert [suivi.ajouter(0, r) for r in ["oui", "non", "oui", "oui", "oui"]] == [False, False, False, True, False]
    assert suivi.ajouter(1, "oui") is False


@pytest.mark.parametrize("brut,attendu", [("Oui.", "oui"), ("yes", "oui"), ("Non", "non"), ("« oui »", "oui"),
                                          ("Je ne sais pas", "incertain"), ("", "incertain")])
def test_lire_verdict(brut, attendu):
    assert lire_verdict(brut) == attendu
