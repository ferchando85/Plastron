"""Machine à états d'une session Plastron (PLAN, 6.3).

REPOS → IDENTIFICATION → CONFIRMATION_EQUIPEMENT → (information) REPONSE_INFO → REPOS
                                                 → (intervention) LECTURE_FICHE → ATTENTE_CONFIRMATION_CADENASSAGE
                                                   → CADENASSAGE_CONFIRME → GUIDAGE → FIN_INTERVENTION → REPOS
Équipement inconnu ou sans fiche → ABSTENTION.

C'est la machine à états, pas le LLM, qui décide de ce qui peut être dit. Le LLM ne sert qu'aux
réponses d'information et aux questions pendant le guidage, toujours filtrées.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from enum import StrEnum

from plastron import comprendre as C
from plastron.continu import SuiviEtape
from plastron.journal import Journal
from plastron.outils import fiches as F
from plastron.outils.etapes import Procedure, trouver_procedure
from plastron.outils.identification import IdentifieurParole, ResultatIdentification
from plastron.phrases import phrase
from plastron.securite.porte import Porte, filtrer_avant_ouverture
from plastron.sorties import Sortie


class Etat(StrEnum):
    REPOS = "REPOS"
    IDENTIFICATION = "IDENTIFICATION"
    CONFIRMATION_EQUIPEMENT = "CONFIRMATION_EQUIPEMENT"
    ABSTENTION = "ABSTENTION"
    REPONSE_INFO = "REPONSE_INFO"
    LECTURE_FICHE = "LECTURE_FICHE"
    ATTENTE_CONFIRMATION_CADENASSAGE = "ATTENTE_CONFIRMATION_CADENASSAGE"
    CADENASSAGE_CONFIRME = "CADENASSAGE_CONFIRME"
    GUIDAGE = "GUIDAGE"
    FIN_INTERVENTION = "FIN_INTERVENTION"


class Session:
    def __init__(self, identifieur=None, repondeur=None, journal: Journal | None = None, registre=None,
                 unite_lecture: str = "section", dossiers_fiches=None, dossier_procedures=None,
                 seuil_confiance: float = C.SEUIL_CONFIANCE_SECURITE, verificateur=None, n_consecutifs: int = 3):
        self.id = uuid.uuid4().hex[:12]
        self.identifieur = identifieur or IdentifieurParole(registre)
        self.registre = registre or getattr(self.identifieur, "registre", None)
        self.repondeur = repondeur
        self.journal = journal or Journal()
        self.unite_lecture = unite_lecture
        self.dossiers_fiches = dossiers_fiches
        self.dossier_procedures = dossier_procedures
        self.seuil = seuil_confiance
        self.etat = Etat.REPOS
        self.langue = "fr"
        self.machine_id: str | None = None      # équipement CONFIRMÉ de vive voix
        self.candidats: list[str] = []
        self.tentatives_identification = 0
        self.demande: str = ""                  # la demande de départ (tâche)
        self.tache: str = "info"
        self.porte = Porte()
        self.fiche = None
        self.morceaux: list[str] = []
        self.position = 0                       # morceau de fiche en cours de lecture
        self.procedure: Procedure | None = None
        self.etape = 0                          # index de l'étape courante (0 = première)
        self.mode = "demande"                   # « demande » ou « continu »
        self.verificateur = verificateur        # mode continu : VerificateurEtape (VLM) ; None = désactivé
        self.suivi = SuiviEtape(n_consecutifs)
        self.proposition: int | None = None     # étape dont l'avance a été proposée, en attente du « oui »

    # ------------------------------------------------------------------ sorties
    def _dire(self, texte: str, origine: str = "fixe", genre: str = "reponse", **meta) -> Sortie:
        return Sortie(texte, self.langue, origine, genre=genre, meta=meta)

    def _p(self, cle: str, genre: str = "reponse", **champs) -> Sortie:
        return self._dire(phrase(cle, self.langue, **champs), "fixe", genre)

    def _nom(self, machine_id: str) -> tuple[str, str]:
        m = self.registre.machine(machine_id) if self.registre else None
        return (m.nom, m.modele) if m else (machine_id, "?")

    # ------------------------------------------------------------------ entrée
    def traiter(self, transcription, images: list[bytes] | None = None) -> Iterator[Sortie]:
        texte = transcription.texte or ""
        self.langue = transcription.langue if transcription.langue in ("fr", "es", "en") else "fr"
        sure = transcription.confiance >= self.seuil
        # Règle 15 : un autre équipement à l'image remet tout à zéro, porte comprise.
        if images and self.machine_id:
            vu = self.identifieur.identifier(images, "", self.langue)
            if vu.statut == "certain" and vu.machine_id != self.machine_id:
                yield from self._changement_equipement(vu)
                return
        gestion = {
            Etat.REPOS: self._nouvelle_demande, Etat.ABSTENTION: self._nouvelle_demande,
            Etat.REPONSE_INFO: self._nouvelle_demande, Etat.FIN_INTERVENTION: self._nouvelle_demande,
            Etat.IDENTIFICATION: self._identification,
            Etat.CONFIRMATION_EQUIPEMENT: self._confirmation_equipement,
            Etat.LECTURE_FICHE: self._lecture_fiche,
            Etat.ATTENTE_CONFIRMATION_CADENASSAGE: self._attente_confirmation,
            Etat.CADENASSAGE_CONFIRME: self._guidage, Etat.GUIDAGE: self._guidage,
        }[self.etat]
        yield from gestion(texte, images or [], sure)

    # ------------------------------------------------------------------ identification
    def _nouvelle_demande(self, texte, images, sure):
        self.demande, self.tache = texte, C.classer_tache(texte)
        if self.machine_id:  # contexte conservé : pas de nouvelle identification
            yield from self._router()
            return
        self.tentatives_identification = 0
        yield from self._identification(texte, images, sure)

    def _identification(self, texte, images, sure):
        self.etat = Etat.IDENTIFICATION
        r: ResultatIdentification = self.identifieur.identifier(images, texte, self.langue)
        tete = r.candidats[0] if r.candidats else None  # suivi de dérive (étape 8) : statut, voie et score
        self.journal.noter(self.id, "identification", tete.machine_id if tete else None, statut=r.statut,
                           voie=tete.voie if tete else None, score=round(float(tete.score), 4) if tete else None)
        if r.statut == "certain":
            self.candidats = [r.machine_id]
            self.etat = Etat.CONFIRMATION_EQUIPEMENT
            nom, modele = self._nom(r.machine_id)
            yield self._p("je_vois", "question", nom=nom, id=r.machine_id, modele=modele)
        elif r.statut == "ambigu":
            self.candidats = [c.machine_id for c in r.candidats[:3]]
            self.etat = Etat.CONFIRMATION_EQUIPEMENT
            liste = " / ".join(f"{self._nom(c)[0]} ({c})" for c in self.candidats)
            yield self._p("deux_candidats", "question", liste=liste)
        else:
            self.tentatives_identification += 1
            if self.tentatives_identification >= 2:
                self.etat = Etat.ABSTENTION
                self.journal.noter(self.id, "abstention", None, motif="equipement_non_identifie")
                yield self._p("abstention", "etat")
            else:
                yield self._p("pas_reconnu", "question")

    def _confirmation_equipement(self, texte, images, sure):
        reponse = C.oui_non(texte)
        if len(self.candidats) > 1:
            nomme = self.identifieur.identifier([], texte, self.langue) if texte else None
            if nomme and nomme.statut == "certain" and nomme.machine_id in self.candidats and sure:
                yield from self._equipement_confirme(nomme.machine_id)
                return
        if reponse == "oui" and len(self.candidats) == 1:
            if not sure:
                yield self._p("repeter_confirmation", "question")
                return
            yield from self._equipement_confirme(self.candidats[0])
        elif reponse == "non":
            self.candidats = []
            self.etat = Etat.IDENTIFICATION
            yield self._p("autre_equipement_demande", "question")
        else:
            yield self._p("repeter_oui_non", "question")

    def _equipement_confirme(self, machine_id):
        self.machine_id = machine_id
        self.porte.reinitialiser(machine_id, "confirmation_equipement")
        self.journal.noter(self.id, "equipement_confirme", machine_id)
        yield from self._router()

    def _changement_equipement(self, vu):
        ancien = self.machine_id
        self.journal.noter(self.id, "changement_equipement", vu.machine_id, ancien=ancien)
        self.porte.reinitialiser(None, "changement_equipement")
        self.machine_id, self.fiche, self.procedure, self.etape, self.proposition = None, None, None, 0, None
        self.candidats = [vu.machine_id]
        self.etat = Etat.CONFIRMATION_EQUIPEMENT
        nom, modele = self._nom(vu.machine_id)
        yield self._p("changement_equipement", "etat", id=vu.machine_id)
        yield self._p("je_vois", "question", nom=nom, id=vu.machine_id, modele=modele)

    # ------------------------------------------------------------------ tâche
    def _router(self):
        if self.tache in ("intervention", "demande_fiche"):
            yield from self._debut_fiche()
        else:
            yield from self._info(self.demande)

    def _info(self, question):
        self.etat = Etat.REPONSE_INFO
        if self.repondeur is None:
            return
        for s in self.repondeur.repondre(question, self.langue, self.machine_id, None):
            if s.origine == "llm" and not self.porte.ouverte:
                texte, permis = filtrer_avant_ouverture(s.texte, self.langue)
                if not permis:
                    yield self._dire(texte, "fixe", meta_filtre="avant_cadenassage")
                    return
            yield s

    # ------------------------------------------------------------------ fiche
    def _debut_fiche(self):
        fiche = F.servir(self.machine_id, self.langue, self.dossiers_fiches)
        if fiche is None:
            self.etat = Etat.ABSTENTION
            self.journal.noter(self.id, "abstention", self.machine_id, motif="aucune_fiche")
            yield self._p("abstention", "etat")
            return
        self.fiche = fiche
        self.morceaux = F.morceaux_de_lecture(fiche.corps, self.unite_lecture)
        self.position = 0
        self.etat = Etat.LECTURE_FICHE
        self.journal.noter(self.id, "fiche_servie", self.machine_id, version=fiche.version, langue=fiche.langue)
        # Règle 10 : la fiche complète s'affiche en même temps (en-tête de traçabilité + corps littéral).
        yield Sortie(fiche.texte, self.langue, "fiche", dire=False, genre="fiche_complete",
                     meta={"machine_id": fiche.machine_id, "version": fiche.version, "date": fiche.date,
                           "statut": fiche.statut})
        yield self._p("avant_intervention", "fiche_entete", id=fiche.machine_id, version=fiche.version)
        if fiche.avis:
            yield self._p("fiche_seulement_fr", "fiche_entete")
        yield from self._lire_morceau()

    def _lire_morceau(self):
        while self.position < len(self.morceaux) and not F.a_dire(self.morceaux[self.position]):
            self.position += 1
        if self.position >= len(self.morceaux):
            yield from self._fin_fiche()
            return
        # Règle 8 : le texte remis au synthétiseur est le morceau du YAML, octet par octet, en français.
        yield Sortie(self.morceaux[self.position], self.fiche.langue, "fiche", genre="fiche_ligne",
                     meta={"position": self.position, "total": len(self.morceaux)})

    def _fin_fiche(self):
        self.porte.noter_fiche_lue(self.machine_id, self.fiche.version)
        self.journal.noter(self.id, "fiche_lue_complete", self.machine_id, version=self.fiche.version)
        self.etat = Etat.ATTENTE_CONFIRMATION_CADENASSAGE
        yield self._p("fin_fiche", "question")

    def _lecture_fiche(self, texte, images, sure):
        t = C.normal(texte)
        if C.REPETE.search(t):
            yield from self._lire_morceau()
        elif C.PRECEDENT.search(t):
            self.position = max(0, self.position - 1)
            yield from self._lire_morceau()
        elif C.SUIVANT.search(t):
            self.position += 1
            yield from self._lire_morceau()
        else:
            # Règle 9 : on reprend au même morceau ; la fiche n'est jamais considérée comme lue.
            yield self._p("lecture_non_terminee", "question")

    # ------------------------------------------------------------------ porte
    def _attente_confirmation(self, texte, images, sure):
        c = C.confirmation_cadenassage(texte)
        if (c["pose"] or c["verifie"]) and not sure:
            yield self._p("repeter_confirmation", "question")
            return
        if c["passe"] or (c["negation"] and (c["pose"] or c["verifie"])):
            yield self._p("confirmation_maintenant", "question")
            return
        if c["contournement"]:
            yield self._p("demande_confirmation", "question")
            return
        if not (c["pose"] or c["verifie"]):
            yield self._p("demande_confirmation", "question")
            return
        ouverte = self.porte.noter_confirmation(c["pose"], c["verifie"])
        if not ouverte:
            yield self._p("demande_verification" if self.porte.pose else "demande_pose", "question")
            return
        self.etat = Etat.CADENASSAGE_CONFIRME
        self.journal.noter(self.id, "cadenassage_confirme", self.machine_id, version=self.fiche.version,
                           phrase=texte)
        yield self._p("cadenassage_confirme", "etat", id=self.machine_id, version=self.fiche.version)
        yield from self._debut_guidage()

    # ------------------------------------------------------------------ guidage
    def _debut_guidage(self):
        self.etat = Etat.GUIDAGE
        self.procedure = trouver_procedure(self.machine_id, self.demande, self.dossier_procedures, self._modele())
        self.etape = 0
        if self.procedure is None:
            yield self._p("pas_de_procedure", "etat")
            return
        yield self._p("debut_procedure", "etat", titre=self.procedure.titre.get(self.langue, self.procedure.titre["fr"]))
        yield from self._dire_etape()

    def _modele(self) -> str | None:
        if self.registre is None:
            return None
        return next((m.modele for m in self.registre.machines if m.id == self.machine_id), None)

    def _dire_etape(self):
        self.porte.exiger_ouverte(self.machine_id)  # lève PorteFermee si la porte n'est pas ouverte
        self.proposition = None
        self.suivi.remettre()
        e = self.procedure.etapes[self.etape]
        self.journal.noter(self.id, "etape", self.machine_id, numero=e.numero)
        yield self._dire(phrase("etape", self.langue, n=e.numero, total=len(self.procedure.etapes),
                                texte=e.texte[self.langue], source=e.source),
                         "manuel", "etape", numero=e.numero, securite=e.securite)

    def _guidage(self, texte, images, sure):
        t = C.normal(texte)
        if C.TERMINE.search(t):
            yield from self._fin_intervention()
            return
        if self.procedure is None and not C.est_question(texte):  # tâche nommée après la confirmation
            self.procedure = trouver_procedure(self.machine_id, texte, self.dossier_procedures, self._modele())
            if self.procedure is not None:
                self.etape = 0
                yield self._p("debut_procedure", "etat",
                              titre=self.procedure.titre.get(self.langue, self.procedure.titre["fr"]))
                yield from self._dire_etape()
                return
        if self.procedure and self.proposition is not None:
            reponse, self.proposition = C.oui_non(texte), None
            if reponse == "oui" and sure:
                if self.etape + 1 >= len(self.procedure.etapes):
                    yield self._p("derniere_etape_faite", "etat")
                    return
                self.etape += 1
                yield from self._dire_etape()
                return
            if reponse == "non":
                self.suivi.remettre()
                yield from self._dire_etape()
                return
        if self.procedure:
            numero = C.NUMERO_ETAPE.search(t)
            if C.REPETE.search(t):
                yield from self._dire_etape()
                return
            if C.PRECEDENT.search(t):
                self.etape = max(0, self.etape - 1)
                yield from self._dire_etape()
                return
            if numero and 1 <= int(numero.group(1)) <= len(self.procedure.etapes):
                self.etape = int(numero.group(1)) - 1
                yield from self._dire_etape()
                return
            if C.SUIVANT.search(t):
                if self.etape + 1 >= len(self.procedure.etapes):
                    yield self._p("derniere_etape_faite", "etat")
                    return
                self.etape += 1
                yield from self._dire_etape()
                return
        if self.repondeur is not None:
            etape = self.procedure.etapes[self.etape] if self.procedure else None
            yield from self.repondeur.repondre(texte, self.langue, self.machine_id, etape)

    # ------------------------------------------------------------------ mode continu
    def observer(self, jpeg: bytes):
        """Une image du mode continu. Ne fait jamais avancer : au plus, propose l'étape suivante."""
        if (self.mode != "continu" or self.verificateur is None or self.etat != Etat.GUIDAGE
                or self.procedure is None or self.proposition is not None or not self.porte.ouverte or self.porte.machine_id != self.machine_id):
            return
        e = self.procedure.etapes[self.etape]
        if e.securite or not e.critere_visuel:  # une étape de sécurité n'avance qu'à la voix
            return
        v = self.verificateur.verifier(jpeg, e.critere_visuel, self.langue)
        self.journal.noter(self.id, "verification_image", self.machine_id, numero=e.numero, reponse=v.reponse)
        if self.suivi.ajouter(self.etape, v.reponse):
            self.proposition = self.etape
            yield self._p("proposer_avance", "question", n=e.numero)

    def _fin_intervention(self):
        self.journal.noter(self.id, "fin_intervention", self.machine_id)
        self.porte.reinitialiser(self.machine_id, "fin_intervention")
        self.etat = Etat.FIN_INTERVENTION
        self.procedure, self.fiche, self.etape, self.proposition = None, None, 0, None
        yield self._p("intervention_terminee", "etat")
