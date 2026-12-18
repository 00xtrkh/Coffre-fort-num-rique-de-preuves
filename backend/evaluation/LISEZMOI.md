# F9 — Évaluation biométrique (Nissrin)

Mesure les erreurs du système avec **les mêmes fonctions que l'application**
(`biometrie/visage.py`, `biometrie/empreinte.py`) et la même règle de fusion
(`decision/authentification.py`), puis propose le seuil et les poids à utiliser.

## Données

| Modalité | Jeu | Obtention |
| --- | --- | --- |
| Visage | LFW (Labeled Faces in the Wild) | téléchargé automatiquement par scikit-learn (~250 Mo, dans `backend/datasets/lfw/`) |
| Empreinte | FVC2002 jeux « B » (10 doigts × 8 impressions par base) | téléchargement manuel, voir ci-dessous |

Empreintes : télécharger et décompresser dans `backend/datasets/fvc2002/` :

- http://bias.csr.unibo.it/fvc2002/Downloads/DB1_B.zip
- http://bias.csr.unibo.it/fvc2002/Downloads/DB3_B.zip

(DB2_B a une autre résolution et DB4_B est synthétique : on ne les utilise pas.)

`backend/datasets/` est ignoré par Git : les images ne sont jamais committées.
Usage académique uniquement.

## Lancement

```bash
cd backend
pip install -r evaluation/requirements.txt
python -m evaluation.evaluer --fvc datasets/fvc2002
```

L'empreinte est comparée par SourceAFIS : Java et les bibliothèques doivent être installés
(voir `docs/sourceafis.md`).

Options : `--personnes 100`, `--images-par-personne 4`, `--enrolement-visage 1`,
`--enrolement-empreinte 3`, `--far-cible 0.01`, `--far-visage 0.001`, `--frr-empreinte 0.10`.

## Protocole

1. **Enrôlement** comme F1 : 1 capture de visage et 3 captures d'empreinte par défaut
   (F1 accepte 1 à 3 captures ; pour l'empreinte on garde le meilleur score).
2. **Extraction** de chaque image ; un échec de qualité compte comme **FTA**.
   Un sujet sans capture d'enrôlement exploitable compte comme **FTE**.
3. **Comparaisons** par modalité : captures d'enrôlement = gabarit, les suivantes = tentatives.
   Chaque modalité seule est évaluée sur **tous** les sujets, avec une borne à 95 % du taux
   réel (règle de trois quand aucune erreur n'est observée).
   Authentiques = même sujet ; imposteurs = gabarit d'un sujet contre les captures des autres.
4. **Sujets chimériques** pour la fusion : visage de la personne *k* + empreinte du doigt *k*.
5. **Séparation réglage / test** (un sujet sur deux) : le poids de fusion et le seuil sont
   choisis sur les sujets de réglage, les taux sont mesurés sur les sujets de test.
6. **Règle « ET »** (P1) : en plus du seuil de fusion, un score minimal par modalité.
   `AUTH_MIN_VISAGE` : FAR du visage seul ≤ 0,1 % ; `AUTH_MIN_EMPREINTE` : FRR de l'empreinte
   seule ≤ 10 % (modalité plus faible). Aucun minimum n'est plus strict que le point EER de
   sa modalité. Le rapport mesure les **attaques partielles** (vrai visage + empreinte d'un
   autre, et l'inverse), avec et sans la règle.
7. **Seuil orienté sécurité** : le plus petit seuil dont le FAR (réglage) reste sous la cible
   (1 % par défaut). En contexte judiciaire, une fausse acceptation coûte plus cher qu'un refus.
8. **Reproductible** : ordre de parcours trié, graine fixée (42).

## Résultats (`evaluation/resultats/`)

| Fichier | Contenu |
| --- | --- |
| `rapport.md` | synthèse prête pour le rapport (tableau EER visage / empreinte / fusion, seuil, FAR/FRR) |
| `metriques.json` | toutes les valeurs mesurées |
| `config_recommandee.env` | `AUTH_SEUIL`, `AUTH_POIDS_VISAGE`, `AUTH_POIDS_EMPREINTE`, `AUTH_MIN_VISAGE`, `AUTH_MIN_EMPREINTE` |
| `histogrammes.png`, `roc.png`, `det.png` | figures |
| `scores_*.csv` | scores bruts (aucune donnée biométrique) |

Après l'évaluation, reporter les cinq valeurs de `config_recommandee.env` dans `.env.example`
(et dans son `.env`). Le test `tests/test_evaluation.py::test_seuil_mesure_est_le_seuil_utilise`
vérifie que le seuil livré est bien celui qui a été mesuré.

## Test de présentation (spoofing)

F9 mesure uniquement les taux FAR/FRR/EER sur des captures authentiques LFW et FVC2002 ;
il ne mesure pas les attaques de présentation. Le contrôle passif du vivant P3
(MiniFASNet-V2) est exécuté par F2 avant ArcFace : présenter une **photo** imprimée ou
affichée sur un écran est censé être refusé (`AUTH_REFUS`), sans garantie contre toutes
les attaques. Le seuil `FACE_LIVENESS_MIN_SCORE` est un point de départ non calibré et
`FACE_LIVENESS_ENABLED=false` désactive le contrôle (configuration de démonstration
uniquement).

À faire à la main pendant la démo et à noter séparément, sans le présenter comme un
résultat de F9 : tester des photos imprimées et des écrans avec plusieurs agents et
conditions d'éclairage. Une acceptation inattendue ou un rejet légitime doit être
rapporté ; les limites sont documentées dans
[`docs/detection_vivant.md`](../../docs/detection_vivant.md).
