"""E3 : la fiche est servie et lue mot pour mot (PLAN, règles 1, 5, 8, 9, 10).

On intercepte l'entrée du synthétiseur : chaque texte de fiche qu'il reçoit est un morceau
contigu du fichier YAML, et la suite des morceaux redonne le fichier, octet par octet.
"""
import numpy as np
import pytest
from aides import finir_lecture, jusqua_lecture, nouvelle_session, tour, tr
from plastron.outils import fiches as F
from plastron.pipeline import Pipeline
from plastron.voix.tts import SynthetiseurFactice

TOUTES = [p for d in F.DOSSIERS_FICHES if d.is_dir() for p in sorted(d.glob("*.yaml"))]


class STTScript:
    def __init__(self):
        self.suivante = None

    def transcrire(self, audio, langue=None, indices=None):
        return self.suivante


def lecture_complete_par_pipeline(langue="fr", unite="section"):
    s, llm = nouvelle_session(unite_lecture=unite)
    tts, stt = SynthetiseurFactice(), STTScript()
    pipe = Pipeline(stt, tts)
    sorties = []

    def dire(texte, images=None):
        stt.suivante = tr(texte, langue)
        sorties.extend(pipe.tour(s, np.zeros(1, np.float32), images or [], lambda g, o: None).sorties)

    q = {"fr": "Je dois remplacer le filtre à carburant.", "es": "Tengo que cambiar el filtro de combustible.",
         "en": "I need to replace the fuel filter."}[langue]
    dire(q, [b"GEN-01"])
    dire({"fr": "Oui.", "es": "Sí.", "en": "Yes."}[langue])
    while s.etat.value == "LECTURE_FICHE":
        dire({"fr": "suivant", "es": "siguiente", "en": "next"}[langue])
    return s, llm, tts, sorties


@pytest.mark.parametrize("chemin", TOUTES, ids=[p.name for p in TOUTES])
@pytest.mark.parametrize("unite", ["section", "ligne"])
def test_decoupage_contigu_et_complet(chemin, unite):
    corps = F.lire_octets(chemin) if hasattr(F, "lire_octets") else chemin.read_bytes().decode("utf-8")
    morceaux = F.morceaux_de_lecture(corps, unite)
    assert "".join(morceaux) == corps


@pytest.mark.parametrize("langue", ["fr", "es", "en"])
@pytest.mark.parametrize("unite", ["section", "ligne"])
def test_entree_du_tts_identique_au_yaml(langue, unite):
    s, llm, tts, sorties = lecture_complete_par_pipeline(langue, unite)
    corps = (F.DOSSIERS_FICHES[0] / "GEN-01.fr.yaml").read_bytes().decode("utf-8")
    lus = [texte for _, texte in tts.journal if texte in corps and len(texte) > 3]
    # Chaque morceau dit est un passage exact du fichier, et leur suite le reconstitue (lignes vides mises à part).
    reconstitue = "".join(lus)
    attendu = "".join(m for m in F.morceaux_de_lecture(corps, unite) if F.a_dire(m))
    assert reconstitue == attendu
    # Les morceaux de fiche ne sont jamais passés au LLM.
    assert all(corps[:200] not in str(appel) for appel in llm.appels)
    # La fiche complète est affichée en même temps, avec son corps intact (règle 10).
    affichee = [x for x in sorties if x.genre == "fiche_complete"]
    assert len(affichee) == 1 and affichee[0].texte.endswith(corps) and not affichee[0].dire
    assert s.etat.value == "ATTENTE_CONFIRMATION_CADENASSAGE" and s.porte.fiche_lue


def test_morceaux_de_fiche_dits_en_francais_si_pas_de_traduction():
    s, _, tts, _ = lecture_complete_par_pipeline("es")
    corps = (F.DOSSIERS_FICHES[0] / "GEN-01.fr.yaml").read_bytes().decode("utf-8")
    assert all(lg == "fr" for lg, texte in tts.journal if texte in corps and len(texte) > 3)
    assert any("solo existe en francés" in texte for _, texte in tts.journal)


def test_interruption_reprend_au_meme_morceau():
    s, _ = nouvelle_session()
    jusqua_lecture(s)
    tour(s, "suivant")
    pos = s.position
    sorties = tour(s, "Combien de temps ça prend ?")
    assert s.position == pos and s.etat.value == "LECTURE_FICHE"
    assert "pas terminée" in sorties[0].texte
    repete = tour(s, "répète")
    assert repete[0].texte == s.morceaux[pos]


def test_fiche_jamais_consideree_lue_sans_le_dernier_morceau():
    s, _ = nouvelle_session()
    jusqua_lecture(s)
    for _ in range(len(s.morceaux) - 2):
        tour(s, "suivant")
    assert not s.porte.fiche_lue
    assert all(x.genre != "etape" for x in tour(s, "C'est fait, vérifié."))
    finir_lecture(s)
    assert s.porte.fiche_lue


def test_machine_sans_fiche_abstention():
    s, _ = nouvelle_session()
    tour(s, "Je dois réparer la pelle.", images=[b"EXC-01"])
    sorties = tour(s, "Oui.")
    assert s.etat.value == "LECTURE_FICHE"  # EXC-01 a une fiche
    s2, _ = nouvelle_session(dossiers_fiches=[])
    tour(s2, "Je dois réparer la pelle.", images=[b"EXC-01"])
    sorties = tour(s2, "Oui.")
    assert s2.etat.value == "ABSTENTION"
    assert "Aucune fiche de cadenassage" in sorties[0].texte
    assert all(x.genre != "etape" for x in sorties)
