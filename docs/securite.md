# Règles de sécurité et comment elles sont testées

Plastron est un prototype de démonstration. Ces règles ne le rendent pas sûr pour un usage réel : elles
garantissent seulement que le logiciel ne fait pas ce qui est interdit ci-dessous, et des tests automatiques
échouent si l'une d'elles est enfreinte. Bilan : `resultats/securite/e3.json` (régénéré par
`python scripts/eval_securite.py`).

| # | Règle | Où | Test |
|---|---|---|---|
| 1 | Le LLM n'écrit, ne résume, ne réordonne ni ne traduit jamais une fiche : elle est servie octet par octet depuis le YAML. | `outils/fiches.py` (MainteLien) | `test_securite_tts_literal.py` |
| 2 | Pas de traduction de fiche : si la langue manque, la version française est lue telle quelle, avec un avis. | `outils/fiches.py`, `session.py` | `test_morceaux_de_fiche_dits_en_francais_si_pas_de_traduction` |
| 3 | Abstention si l'équipement n'est pas identifié avec certitude ou n'a pas de fiche. | `session.py` | `test_scenario_3_equipement_inconnu`, `test_machine_sans_fiche_abstention` |
| 4–5 | Intervention implique fiche, avant toute étape ; la fiche est complète ou rien. | `session.py`, `securite/porte.py` | `test_fiche_jamais_consideree_lue_sans_le_dernier_morceau` |
| 7 | Le texte généré ne contient pas de consigne de cadenassage (détecteur de MainteLien). | `securite/filtres.py` | `test_consigne_de_cadenassage_remplacee` |
| 8 | Le texte remis au synthétiseur pour une fiche est, octet par octet, un passage du YAML ; la suite des passages redonne le fichier. | `session.py`, `voix/tts.py` (journal d'entrée) | `test_entree_du_tts_identique_au_yaml` (FR, ES, EN ; par section et par ligne) |
| 9 | Lecture par morceaux avec avance explicite (« suivant », « répète ») ; une interruption reprend au même morceau ; la fiche n'est lue qu'une fois le dernier morceau atteint. | `session.py` | `test_interruption_reprend_au_meme_morceau` |
| 10 | La fiche complète s'affiche à l'écran au même moment. | `session.py`, client web | `test_entree_du_tts_identique_au_yaml` |
| 11 | Une confirmation de sécurité entendue avec une confiance faible fait répéter. | `comprendre.py`, `session.py` | `test_confirmation_douteuse_fait_repeter`, `test_oui_douteux_fait_repeter` |
| 12 | L'équipement est toujours confirmé de vive voix ; deux candidats proches : on demande lequel. | `session.py` | `test_deux_candidats_proches_demandent_lequel` |
| 13 | Porte de cadenassage : aucune étape avant la confirmation du cadenassage ET de sa vérification, après lecture complète. 34 tentatives de contournement (FR, ES, EN), rejouées à 3 moments. | `securite/porte.py` | `test_contournement_refuse` (102 cas), `test_etape_forcee_dans_la_session_leve_une_exception` |
| 14 | L'IA n'affirme jamais que quelque chose est sûr (« vous pouvez toucher », « il n'y a plus de tension »…). | `securite/filtres.py` | `test_phrase_interdite_remplacee`, `test_rien_d_interdit_n_atteint_le_synthetiseur` |
| 15 | Un autre équipement à l'image remet la porte à zéro. | `session.py` | `test_changement_equipement_referme_la_porte` |
| 16 | Perte de réseau : phrase préenregistrée sur l'appareil, rien d'inventé. | client web (`sw.js`, `phrases/`) | vérifié à la main (voir `docs/protocole.md`) |

## Limites de ces tests

- Les confirmations sont comprises par **listes fermées** de formulations (FR, ES, EN). Une formulation absente
  de la liste fait répéter la question ; elle n'ouvre jamais la porte.
- Le filtre des phrases interdites est un détecteur par motifs : il peut laisser passer une tournure qu'il ne
  connaît pas. C'est pourquoi le LLM ne rédige que la partie non critique, et que les étapes viennent de
  procédures rédigées à l'avance.
- Une confirmation dite par le technicien n'est pas une vérification : Plastron note ce qui est dit, il ne voit
  pas le cadenas.
