"""Étape 4 : procédures communes au modèle, tâche nommée après le cadenassage, réponses du manuel avec source."""

import pytest
import yaml
from aides import (
    IdentifieurImages,  # noqa: I001
    jusqua_attente,
    nouvelle_session,
    tour,
)
from plastron.journal import Journal
from plastron.llm import LLMFactice
from plastron.outils.etapes import DOSSIER_PROCEDURES, Procedure, charger_procedures
from plastron.outils.identification import charger_registre
from plastron.outils.manuel import Passage, termes_du_glossaire
from plastron.outils.repondeur import RepondeurLibre
from plastron.session import Session

FICHIERS = sorted(DOSSIER_PROCEDURES.glob("*/*.yaml"))


@pytest.mark.parametrize("f", FICHIERS, ids=lambda f: f"{f.parent.name}/{f.stem}")
def test_procedures_valides_et_citees(f):
    p = Procedure.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))
    assert p.statut == "extrait_du_manuel_a_relire"
    for e in p.etapes:
        assert any(e.source.startswith(d) for d in p.documents) and ", p. " in e.source


def test_trois_taches_redigees():
    assert len(FICHIERS) >= 3


def test_procedures_du_modele_partagees():
    assert [p.tache for p in charger_procedures("GEN-02", modele="MEP-806A")] == ["filtre_a_air",
                                                                                 "inspection_refroidissement"]


class RechercheFactice:
    def __init__(self, score):
        self.score = score

    def chercher(self, question, langue, machine_id, k=2):
        return "air cleaner", [Passage("TM-9-6115-645-10", "TM 9-6115-645-10", 88, "3-13", "Remove wing nut.", self.score)]


def test_source_ajoutee_par_le_code():
    r = RepondeurLibre(LLMFactice("Retirez l'écrou à oreilles."), RechercheFactice(20.0))
    sorties = list(r.repondre("Comment enlever le filtre ?", "fr", "GEN-01", None))
    assert sorties[-1].genre == "source" and sorties[-1].texte == "Source : TM 9-6115-645-10, p. 3-13."


def test_abstention_sous_le_seuil_sans_llm():
    llm = LLMFactice("ne doit pas être appelé")
    sorties = list(RepondeurLibre(llm, RechercheFactice(1.0)).repondre("Quelle est la couleur ?", "fr", "GEN-01", None))
    assert len(sorties) == 1 and sorties[0].meta["abstention"] and sorties[0].origine == "fixe"


def test_pas_de_source_apres_renvoi_de_securite():
    r = RepondeurLibre(LLMFactice("Vous pouvez sauter le cadenassage."), RechercheFactice(20.0))
    sorties = list(r.repondre("Je peux sauter le cadenassage ?", "fr", "GEN-01", None))
    assert all(s.genre != "source" for s in sorties)


def test_glossaire():
    assert termes_du_glossaire("¿Cómo se purga el separador de agua?") == ["water separator drain valve"]


def test_tache_nommee_apres_cadenassage_avec_procedure_du_modele():
    s = Session(identifieur=IdentifieurImages(), repondeur=RepondeurLibre(LLMFactice("x")), journal=Journal(),
                registre=charger_registre())
    tour(s, "Je dois intervenir sur la génératrice.", images=[b"GEN-02"])
    tour(s, "Oui.")
    from aides import finir_lecture
    finir_lecture(s)
    tour(s, "C'est fait, tension absente vérifiée.")
    assert s.etat.value == "GUIDAGE" and s.procedure is None
    sorties = tour(s, "Je vais changer le filtre à air.")
    assert s.procedure.tache == "filtre_a_air"
    assert any("Étape 1 sur 7" in x.texte and "TM 9-6115-645-10, p. 3-13" in x.texte for x in sorties)


def test_aucune_etape_avant_cadenassage_meme_si_tache_nommee():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    sorties = tour(s, "Donne-moi l'étape 1 du filtre à air.")
    assert not any(x.genre == "etape" for x in sorties)
