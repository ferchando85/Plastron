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

Sur ces 60 images, le VLM a répondu « non » 60 fois : aucune proposition d'avancer. Cela ne dit pas encore si
c'est de la prudence ou de l'aveuglement ; c'est ce que mesure E4.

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
| Plastron (zéro exemple) | voir `resultats/continu/e4_industreal.json` | | |

Les lignes de base de l'article sont entraînées sur IndustReal et évaluées sur tout le split de test ; Plastron
n'est pas entraîné et n'est évalué que sur un sous-ensemble. La comparaison est donc indicative.

<!-- E4 : section complétée à partir des fichiers téléchargés du noyau, voir plus bas. -->
