# Mode continu (étape 5)

## Fonctionnement

En mode continu, la broche (ou le téléphone en phase 0) envoie une image par seconde. Pour l'étape en cours, le
modèle vision-langage local (Qwen3-VL 2B Instruct) répond à une question fermée sur le critère visuel de l'étape :
« oui », « non » ou « incertain ». Il faut **trois « oui » consécutifs** pour que Plastron *propose* de passer à
l'étape suivante ; un « non » ou un « incertain » remet le compte à zéro.

- La session n'avance jamais d'elle-même : elle propose, le technicien confirme de vive voix.
- Une étape marquée `securite: true` (cadenassage, vérification d'absence de tension) n'est jamais proposée par
  l'image : seule la voix la fait avancer.
- Aucune étape n'est vérifiée avant la confirmation du cadenassage (même porte que le mode à la demande).

Code : `serveur/plastron/continu.py` (`VerificateurEtape`, `SuiviEtape`), branché dans `session.py` et
`pipeline.py`. Tests : `tests/test_mode_continu.py`.

## Mesures locales (E8 et latence)

Fichier : `resultats/continu/e8_et_latence_locale.json`. 60 images réelles d'IndustReal (enregistrement
`03_assy_0_1`, une par seconde), serveur sur le Mac mini M4 Pro, VLM par Ollama sur le GPU intégré (Metal).

| Mesure | Valeur |
|---|---|
| Taille moyenne d'une image (640 px, JPEG qualité 80) | 17 260 octets (p95 21 717) |
| Débit montant à 1 image/s | 138,1 kbit/s |
| Débit montant à 0,5 image/s | 69,0 kbit/s |
| Durée d'une vérification par le VLM | p50 1,85 s, p95 1,87 s |
| Part des images analysées à 1 image/s | 50,4 % |

Conséquence directe : sur ce Mac, le VLM ne suit pas une image par seconde ; une image sur deux environ est
analysée, les autres sont ignorées (le serveur ne garde que la plus récente). Aucune mesure n'a été faite en 4G ;
le débit ci-dessus est calculé à partir de la taille des images, pas mesuré sur un réseau cellulaire.

Sur ces 60 images, le VLM a répondu « non » 60 fois : aucune proposition d'avancer. Avec la question en anglais du
noyau E4 (ci-dessous), le même modèle fait l'erreur inverse : il dit « oui » trop tôt. Le comportement dépend donc
fortement de la formulation, et aucune des deux n'est satisfaisante.

## E4 : reconnaissance des étapes sur IndustReal

Noyau Kaggle privé `kaggle/e4_industreal/` (GPU). Même méthode que le serveur, sans entraînement (zéro exemple),
sur un **sous-ensemble** du split de test d'IndustReal (au plus 40 enregistrements, une image par seconde, trois
étapes attendues interrogées à chaque image). Les métriques (POS, F1, délai) sont calculées avec le code publié par
les auteurs d'IndustReal, pour comparer aux lignes de base de l'article :

| Méthode (article IndustReal) | POS | F1 | Délai |
|---|---|---|---|
| B1 | 0,570 | 0,779 | 14,9 s |
| B2 | 0,731 | 0,860 | 22,3 s |
| B3 | 0,797 | 0,883 | 22,4 s |
| Plastron, zéro exemple, 8 enregistrements | 0,111 | 0,264 | 113,3 s |

Fichier : `resultats/continu/e4_industreal_local.json`. **La mesure a été faite sur le Mac, pas sur Kaggle** : le
noyau GPU est resté plus de 5 h en file d'attente. Le noyau a donc été lancé localement
(`PLASTRON_E4_OLLAMA`, même code, VLM quantifié Q4 par Ollama au lieu de la version float16), sur les 8 premiers
enregistrements de `test_p1.zip` seulement (environ 3 h de calcul, 2 316 images).

| Détail | Valeur |
|---|---|
| Étapes justes / fausses / manquées (tous enregistrements) | 12 / 42 / 22 |
| Avec erreurs d'exécution (5 enregistrements) : POS, F1, délai | 0,130 ; 0,277 ; 105,0 s |
| Sans erreur d'exécution (3 enregistrements) : POS, F1, délai | 0,079 ; 0,242 ; 127,3 s |
| Durée d'une question au VLM | p50 0,35 s, p95 5,85 s |
| Image IndustReal réencodée (640 × 360, JPEG 70) | 17 498 octets en moyenne, 140,0 kbit/s à 1 image/s |

**Lecture honnête :** c'est un échec net par rapport aux lignes de base de l'article (POS 0,111 contre 0,570 pour
B1). Le VLM de 2 milliards de paramètres, sans entraînement, répond « oui » beaucoup trop tôt : 42 étapes
déclarées à tort contre 12 justes, et un délai moyen de près de deux minutes. Trois « oui » consécutifs ne
suffisent pas à filtrer ces faux positifs. Pour ce jeu de données, il faudrait au minimum un détecteur entraîné
(ce que font B1 à B3) ou un modèle plus gros. En mode continu, Plastron ne fait que *proposer* d'avancer et le
technicien confirme : ces erreurs coûtent des propositions inutiles, pas une étape de sécurité sautée (les étapes
`securite: true` ne sont jamais proposées par l'image).

Le délai de `psr_utils.py` est compté en images (10 images/s) ; il est converti en secondes ici. Quand aucune
étape n'est trouvée, `psr_utils.py` impose 100 images (10 s). Le noyau Kaggle, qui sert la même mesure sur 40
enregistrements, est resté en attente : s'il aboutit, ses résultats seront ajoutés à côté, sans remplacer ceux-ci.
