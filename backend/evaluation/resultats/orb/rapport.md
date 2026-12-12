# Résultats F9 — évaluation biométrique

Généré le 2026-12-12T15:24:36 (graine 42).

## Données

| Modalité | Source | Sujets | Images | FTA (échec qualité) | FTE (enrôlement impossible) |
| --- | --- | --- | --- | --- | --- |
| Visage | LFW | 100 personnes | 400 | 87 | 2 |
| Empreinte | FVC2002 (B) | 20 doigts | 160 | 0 | 0 |

Enrôlement : 1 capture(s) de visage, 3 capture(s) d'empreinte
(F1 accepte 1 à 3 captures par modalité). Les captures suivantes servent de tentatives.

Fusion : 20 sujets chimériques (visage k + doigt k), 10 pour le réglage, 10 pour le test.

## Chaque modalité seule (tous les sujets)

| Modalité | Comparaisons (auth. / imp.) | EER | Erreurs au seuil EER (FA / FR) | FAR max (95 %) | FRR max (95 %) |
| --- | --- | --- | --- | --- | --- |
| Visage | 213 / 20661 | 0.00 % | 0 / 0 | 0.01 % | 1.41 % |
| Empreinte | 100 / 1900 | 31.58 % | 611 / 31 | 34.29 % | 40.63 % |

Un EER de 0 % signifie « aucune erreur observée sur cet échantillon », pas « aucune erreur
possible » : la colonne « max (95 %) » donne le taux réel le plus élevé compatible avec
le nombre de comparaisons (règle de trois quand aucune erreur n'est observée).

Ce n'est pas du surapprentissage : aucun modèle n'est entraîné ici. ArcFace (InsightFace)
a été entraîné sur d'autres bases ; LFW est un jeu de test réputé facile pour ce modèle.

## Comparaison monomodal / multimodal (sujets de test)

| Système | EER |
| --- | --- |
| Visage seul | 0.00 % |
| Empreinte seule | 29.56 % |
| **Fusion** (poids visage 0.55) | **0.00 %** |

## Seuil retenu

- Réglé sur les sujets de réglage pour un FAR ≤ 1.00 % (sécurité avant confort).
- `AUTH_SEUIL=0.3871`, `AUTH_POIDS_VISAGE=0.55`,
  `AUTH_POIDS_EMPREINTE=0.45`.
- Règle « ET » : `AUTH_MIN_VISAGE=0.6683` (FAR visage seul ≤ 0.10 %),
  `AUTH_MIN_EMPREINTE=0.0625` (FRR empreinte seule ≤ 10.00 %).
- Mesuré sur les sujets de test : **FAR = 0.00 %**, **FRR = 10.43 %**
  (bornes à 95 % : FAR ≤ 0.67 %, FRR ≤ 17.36 %).

## Attaques partielles (sujets de test)

Une seule des deux modalités est celle de l'agent : la fusion seule peut se laisser tromper
par la modalité la plus forte ; la règle « ET » exige que les deux soient correctes.

| Attaque | Essais | Acceptés sans règle « ET » | Acceptés avec règle « ET » |
| --- | --- | --- | --- |
| Vrai visage + empreinte d'un autre | 1035 | 100.00 % | **70.82 %** |
| Visage d'un autre + vraie empreinte | 450 | 22.00 % | **0.00 %** |

## Figures

- `histogrammes.png` : distributions des scores authentiques / imposteurs.
- `roc.png` et `det.png` : courbes ROC et DET (visage, empreinte, fusion).

## Limites à discuter dans le rapport

- Peu de sujets pour l'empreinte (jeux FVC2002 B) : les taux ont une grande incertitude.
- Sujets chimériques : visage et empreinte viennent de personnes différentes (pratique
  courante, mais ce n'est pas une vraie base multimodale).
- LFW : photos de presse (biais d'âge, de genre et d'origine, éclairage non contrôlé).
- Aucune détection du vivant : une photo présentée à la caméra n'est pas détectée.
