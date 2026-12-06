# Voix : latence (E1) et mots de commande courts

## Latence E1 (voix seulement, sans caméra)

`scripts/eval_latence.py` → `resultats/latence/`. 50 questions synthétisées par Piper (pas de voix humaine),
client et serveur sur le même Mac mini M4 Pro (boucle locale, pas de réseau sans fil). Délai mesuré : bouton
relâché → premier son de la réponse.

| Reconnaissance vocale | p50 | p95 | Taux d'erreur de mots moyen |
|---|---|---|---|
| faster-whisper small (int8, processeur) | 2 636 ms | 5 827 ms | 6,3 % |
| faster-whisper base (int8, processeur) | 1 728 ms | 4 121 ms | 10,4 % |

Le LLM (Qwen3-VL 2B, Ollama) tourne sur le GPU intégré du Mac (Metal). Ces chiffres ne disent rien du réseau
d'un téléphone en Wi-Fi ou en 4G : la mesure sur le téléphone reste à faire.

## Mots de commande courts (« oui », « suivant », « répète »)

**Défaut trouvé en enregistrant la démonstration.** Avec une voix de synthèse différente de celle des tests,
« Oui. » était détecté comme de l'anglais (la séance passait à l'anglais) et « Suivant. » devenait
« See you later. » ou « S'il vous plaît. ». La porte de sécurité a tenu (rien n'a avancé sans être compris),
mais la séance était inutilisable.

Correction (`pipeline.py`) :
1. un énoncé de moins de 2 s, en cours de séance, est transcrit dans la langue de la séance (la détection de
   langue de Whisper n'est pas fiable sur un mot) ; un énoncé long garde la détection libre ;
2. ces énoncés courts reçoivent les mots de navigation attendus comme indices (`hotwords`) ; les confirmations
   de cadenassage n'en font volontairement pas partie ;
3. un indice peut faire « entendre » un mot dans du bruit : si la confiance reste sous 0,7, l'indice n'est pas
   cru et l'énoncé est retranscrit sans indice.

Mesure (`scripts/eval_mots_courts.py` → `resultats/voix/mots_courts.json`) : 5 voix de synthèse du système par
langue, 4 mots par langue (60 énoncés), et 120 extraits de silence ou de bruit blanc. Un mot compte s'il est
compris par les règles de Plastron avec une confiance d'au moins 0,5 (seuil de sécurité).

| Mode | Mots reconnus | FR | ES | EN | Bruit pris pour une commande |
|---|---|---|---|---|---|
| Sans indice | 36 / 60 | 5 / 20 | 13 / 20 | 18 / 20 | 0 / 120 |
| Avec indices | 59 / 60 | 20 / 20 | 19 / 20 | 20 / 20 | 40 / 120 (« Yeah. ») |
| Politique retenue (indices + contrôle à 0,7) | 59 / 60 | 20 / 20 | 19 / 20 | 20 / 20 | 0 / 120 |

Limites : le seuil de 0,7 a été choisi sur ces mêmes données (vrais mots ≥ 0,81, bruit ≤ 0,60) ; ce sont des
voix de synthèse et du bruit blanc, pas des voix humaines dans un atelier. La mesure E6 (150 phrases enregistrées
par l'auteur, au calme et avec du bruit d'atelier) reste à faire.

**Deuxième défaut trouvé pendant la démonstration.** Selon la voix de synthèse, la demande « filtre à air » était
transcrite « filtraire » ou « filtrer », et la procédure n'était pas trouvée. Correction : ces variantes ont été
ajoutées aux déclencheurs de la procédure (`data/procedures/MEP-806A/filtre_a_air.yaml`), et la voix « Amélie »,
la mieux transcrite, a été retenue pour la démonstration. C'est une rustine sur un cas vu, pas une solution
générale : une autre formulation peut encore échouer.
