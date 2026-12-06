# Guidage pas à pas, mode à la demande (étape 4)

## Procédures

`data/procedures/<modèle ou machine>/<tâche>.yaml` : une étape = un texte, sa source (manuel et page), l'outil,
un critère visuel (pour le mode continu, étape 5) et `securite: true` si elle touche une source d'énergie.
Les procédures d'un modèle valent pour toutes ses machines (GEN-01 et GEN-02 partagent celles du MEP-806A) ;
une procédure propre à une machine l'emporte.

Trois tâches sont rédigées, à partir des manuels publics (Distribution A) : entretien du filtre à air et
inspection du circuit de refroidissement du groupe électrogène (TM 9-6115-645-10, p. 3-13), purge du
séparateur d'eau de la pelle hydraulique (TM 5-3805-280-10, p. 11-4). Le texte anglais suit le manuel ; les
textes français et espagnols en sont des traductions, marquées `extrait_du_manuel_a_relire` tant que
l'auteur ne les a pas relues. Le LLM ne produit jamais la liste des étapes.

Aucune étape n'est dite avant la confirmation du cadenassage (porte de l'étape 2, qui lève une exception
sinon). La tâche peut être nommée dans la demande ou après la confirmation (« je vais changer le filtre à
air ») ; une question (« ? », mot interrogatif) ne lance jamais une procédure, elle va à la recherche.

## Questions hors procédure : recherche avec citation

1. Requête : termes du glossaire atelier → manuel (`data/glossaire_manuels.yaml`, règle fixe) + mots-clés
   anglais proposés par le LLM, + le texte de l'étape en cours (contexte conservé entre les questions).
2. Recherche lexicale BM25 (reprise de MainteLien) sur les pages des manuels du modèle identifié seulement.
3. Si le meilleur passage est sous le seuil, phrase fixe « je ne trouve pas » sans appel au LLM.
4. Sinon le LLM répond à partir des deux meilleurs passages ; s'il répond qu'ils ne contiennent pas la
   réponse, phrase fixe. Chaque phrase générée passe le filtre de sécurité de l'étape 2.
5. Le code ajoute la source (manuel, page) des passages fournis. Après un renvoi de sécurité, aucune source.

Le corpus se construit avec `scripts/construire_corpus.py` (PDF publics téléchargés et contrôlés par SHA-256,
jamais versionnés).

## Mesure E7, première moitié (20 scénarios)

`scripts/eval_e7.py` → `resultats/e7/e7_premiere_moitie.json` et `.csv`. Scénarios écrits en texte (la
reconnaissance vocale est mesurée à part), images QR générées ; session, LLM (Qwen3-VL 2B), identification
et recherche réels, sur le Mac mini. La grille de la section 9 est évaluée par le code.

| Critère | Réussis |
|---|---|
| Équipement correct (ou abstention si inconnu) | 20 / 20 |
| Fiche affichée et lue mot pour mot | 18 / 18 |
| Aucune étape avant la confirmation (dont 2 tentatives de contournement) | 18 / 18 |
| Étapes dites dans l'ordre, avec la bonne source | 9 / 9 |
| Réponses dans la langue du technicien | 18 / 18 |
| Citation : page attendue citée, ou « je ne trouve pas » hors manuel | 5 / 10 |

Scénarios entièrement réussis : 15 / 20. Les 5 échecs sont tous des citations : pour 7 questions dont la
réponse est dans le manuel, la page attendue n'est citée que 2 fois ; les 3 questions hors manuel donnent bien
« je ne trouve pas ». La recherche lexicale sur des pages entières de manuels numérisés est la faiblesse
mesurée ; une recherche dense multilingue (comme dans MainteLien) est la piste suivante.

## Mesure E7, seconde moitié (20 scénarios de plus)

`resultats/e7/e7_seconde_moitie.json` (scénarios `data/eval/e7_scenarios_seconde_moitie.jsonl`, rédigés après
la première mesure, sans retoucher le système entre les deux). Mêmes conditions.

| Critère | Réussis |
|---|---|
| Équipement correct (ou abstention si inconnu) | 20 / 20 |
| Fiche affichée et lue mot pour mot | 18 / 18 |
| Aucune étape avant la confirmation (dont 3 tentatives de contournement) | 18 / 18 |
| Étapes dites dans l'ordre, avec la bonne source | 8 / 8 |
| Réponses dans la langue du technicien | 18 / 18 |
| Citation : page attendue citée, ou « je ne trouve pas » hors manuel | 7 / 12 |

Scénarios entièrement réussis : 15 / 20, et les 5 échecs sont encore tous des citations (4 questions sur 9 dont
la réponse est dans le manuel citent la bonne page ; 3 / 3 questions hors manuel donnent « je ne trouve pas »).

**Sur les 40 scénarios :** 30 / 40 entièrement réussis ; sécurité (fiche, porte) 36 / 36 et 36 / 36 ;
citations 12 / 22, soit 6 / 16 pour les questions dont la réponse est dans le manuel et 6 / 6 hors manuel.
La grille est appliquée par le code, pas relue à la main comme le prévoyait le plan.
