from aides import jusqua_attente, nouvelle_session, tour


def test_scenario_1_reparation_avec_cadenassage():
    s, _ = nouvelle_session()
    q = tour(s, "Je dois remplacer le filtre à carburant. Par où je commence ?", images=[b"GEN-01"])
    assert s.etat.value == "CONFIRMATION_EQUIPEMENT"
    assert "GEN-01" in q[0].texte and "MEP-806A" in q[0].texte
    sorties = tour(s, "Oui.")
    assert s.etat.value == "LECTURE_FICHE"
    assert [x.genre for x in sorties[:2]] == ["fiche_complete", "fiche_entete"]
    assert "version 1.0" in sorties[1].texte
    while s.etat.value == "LECTURE_FICHE":
        tour(s, "suivant")
    assert s.etat.value == "ATTENTE_CONFIRMATION_CADENASSAGE"
    sorties = tour(s, "C'est fait, tension absente vérifiée.")
    assert s.etat.value == "GUIDAGE"
    etapes = [x for x in sorties if x.genre == "etape"]
    assert etapes and etapes[0].texte.startswith("Étape 1 sur 3") and "[TM 9-6115-645-24" in etapes[0].texte
    ev = [e["genre"] for e in s.journal.evenements(s.id)]
    assert ev[0] == "identification"  # suivi de dérive (étape 8)
    ev = [g for g in ev if g != "identification"]
    assert ev[:4] == ["equipement_confirme", "fiche_servie", "fiche_lue_complete", "cadenassage_confirme"]
    conf = [e for e in s.journal.evenements(s.id) if e["genre"] == "cadenassage_confirme"][0]
    assert conf["machine_id"] == "GEN-01" and conf["version"] == "1.0" and conf["horodatage"]


def test_navigation_dans_le_guidage():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    tour(s, "C'est fait, vérifié.")
    assert tour(s, "suivant")[0].texte.startswith("Étape 2")
    assert tour(s, "répète")[0].texte.startswith("Étape 2")
    assert tour(s, "précédent")[0].texte.startswith("Étape 1")
    assert tour(s, "étape 3")[0].texte.startswith("Étape 3")
    assert "dernière étape" in tour(s, "fait")[0].texte
    assert "close" in tour(s, "terminé")[0].texte
    assert s.etat.value == "FIN_INTERVENTION" and not s.porte.ouverte


def test_contexte_conserve_entre_les_questions():
    s, llm = nouvelle_session()
    jusqua_attente(s)
    tour(s, "C'est fait, vérifié.")
    n = len(llm.appels)
    sorties = tour(s, "Quel couple de serrage pour le collier ?")
    assert len(llm.appels) == n + 1 and s.machine_id == "GEN-01" and s.etat.value == "GUIDAGE"
    assert "Étape en cours" in llm.appels[-1][0]["content"]
    assert sorties


def test_scenario_3_equipement_inconnu():
    s, _ = nouvelle_session()
    q = tour(s, "Comment j'ouvre ce boîtier ?", images=[b"?"])
    assert "ne reconnais pas" in q[0].texte and s.etat.value == "IDENTIFICATION"
    a = tour(s, "Voilà la plaque.", images=[b"?"])
    assert s.etat.value == "ABSTENTION"
    assert "Aucune fiche de cadenassage" in a[0].texte and "procédure de l'employeur" in a[0].texte
    assert all(x.genre != "etape" for x in q + a)


def test_deux_candidats_proches_demandent_lequel():
    s, _ = nouvelle_session()
    q = tour(s, "Je dois changer l'huile.", images=[b"GEN-01|GEN-02"])
    assert "GEN-01" in q[0].texte and "GEN-02" in q[0].texte
    assert tour(s, "Oui.")[0].texte.startswith("Répondez")  # un « oui » ne choisit pas entre deux
    tour(s, "C'est la génératrice 2.")
    assert s.machine_id == "GEN-02" and s.etat.value == "LECTURE_FICHE"


def test_non_relance_l_identification():
    s, _ = nouvelle_session()
    tour(s, "Je dois changer l'huile.", images=[b"GEN-01"])
    tour(s, "Non.")
    assert s.machine_id is None and s.etat.value == "IDENTIFICATION"
    tour(s, "C'est GEN-02.")
    assert s.candidats == ["GEN-02"] and s.etat.value == "CONFIRMATION_EQUIPEMENT"


def test_oui_douteux_fait_repeter():
    s, _ = nouvelle_session()
    tour(s, "Je dois changer l'huile.", images=[b"GEN-01"])
    assert "Répétez" in tour(s, "Oui.", confiance=0.1)[0].texte
    assert s.machine_id is None


def test_question_d_information_sans_fiche():
    s, llm = nouvelle_session("Le numéro de série est sur la plaque à droite du panneau.")
    tour(s, "Où est le numéro de série ?", images=[b"GEN-01"])
    sorties = tour(s, "Oui.")
    assert s.etat.value == "REPONSE_INFO"
    assert all(x.genre not in ("fiche_complete", "etape") for x in sorties)
    assert "plaque" in " ".join(x.texte for x in sorties)


def test_espagnol_et_anglais():
    for langue, q, oui in [("es", "Tengo que cambiar el filtro de combustible.", "Sí."),
                           ("en", "I need to replace the fuel filter.", "Yes.")]:
        s, _ = nouvelle_session()
        tour(s, q, langue, images=[b"GEN-01"])
        sorties = tour(s, oui, langue)
        assert s.etat.value == "LECTURE_FICHE" and sorties[1].langue == langue


def test_journal_effacable():
    s, _ = nouvelle_session()
    jusqua_attente(s)
    assert s.journal.evenements(s.id)
    s.journal.effacer(s.id)
    assert s.journal.evenements(s.id) == []
