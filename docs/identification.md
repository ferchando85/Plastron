# Identification de l'équipement (étape 3)

## Cascade

1. **Étiquette d'actif (code QR)** : `PLASTRON:<machine_id>`, lue par zxing-cpp. Un identifiant absent du registre est ignoré.
2. **Plaque du fabricant** : le modèle vision-langage local (Qwen3-VL 2B, via Ollama) ne fait que *transcrire* la
   plaque en JSON (fabricant, modèle, numéro de série). La correspondance avec `data/equipements.yaml` est faite par
   des règles : identifiant d'actif, puis numéro de série, puis modèle. Un modèle partagé par deux machines donne
   « ambigu ».
3. **Similarité visuelle** : encodeur d'images ONNX (DINOv2 small, exporté sur Kaggle) et photos de référence de
   chaque équipement. Décision seulement si le premier score dépasse un seuil et que l'écart avec le deuxième est
   suffisant ; sinon « ambigu » ou abstention.
4. **Fusion** : règle lisible, QR > plaque > visuel > parole. La phrase du technicien ne sert qu'à départager les
   candidats proposés par l'image ; elle ne peut pas imposer un équipement que l'image contredit.
5. **Confirmation de vive voix** dans tous les cas (machine à états, étape 2).

Code : `serveur/plastron/vision/` et `serveur/plastron/outils/identification.py`. Tests :
`tests/test_identification_fusion.py`.

## Mesures (E2)

Toutes les mesures ci-dessous sont **synthétiques** : images générées par programme (étiquettes et plaques
rendues, collées sur un fond, puis tournées, écrasées en perspective, floutées, assombries et compressées en JPEG
640 × 480). Elles mesurent les voies QR et plaque, pas la performance sur des photos réelles.
Fichier : `resultats/identification/e2_synthetique.json` (graine 2026, Mac mini M4 Pro).

- **QR** : 300 images avec étiquette, 100 sans étiquette ou avec un identifiant inconnu.
  Lecture correcte 83,7 % ; aucune mauvaise machine ; abstention 100 % sur les 100 négatifs.
  Par taille de l'étiquette (fraction de la largeur de l'image) : 18,4 % (6 à 10 %), 75,5 % (10 à 15 %),
  95,0 % (15 à 25 %), 100 % (25 à 36 %). L'étiquette doit donc occuper au moins environ 15 % du champ.
- **Plaque** (Qwen3-VL 2B) : 48 plaques, dont 12 d'équipements absents du registre. 48/48 correctes, aucune
  mauvaise machine. Durée par plaque : p50 6,5 s, p95 11,9 s (Ollama sur le GPU intégré du Mac, Metal). Les plaques synthétiques sont nettes
  et imprimées en police standard : ce résultat ne dit rien des plaques réelles, usées ou gravées.
- **Visuel** : pas encore mesuré. Il faut les photos réelles D3 (au moins 15 équipements, environ 25 photos
  chacun, et 10 équipements « inconnus »). Le script est prêt :
  `python scripts/eval_identification.py photos --dossier <collecte>/photos`.
  Les seuils visuels actuels (0,55 et 0,05) sont provisoires et seront recalibrés sur ces photos.

## Encodeurs ONNX

Exportés par le noyau Kaggle privé `kaggle/export_onnx/` (processeur) et vérifiés contre PyTorch sur des entrées
aléatoires : `resultats/kaggle/export_onnx/manifeste_export.json`. Écart maximal ONNX / PyTorch : 2,1 × 10⁻⁵
(DINOv2 small, 384 dimensions) et 3,5 × 10⁻⁶ (SigLIP 2 base, 768 dimensions). Les empreintes SHA-256 du manifeste
ont été recontrôlées après téléchargement. Les fichiers `.onnx` ne sont pas versionnés.
