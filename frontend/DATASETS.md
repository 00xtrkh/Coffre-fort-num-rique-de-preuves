# Jeu de démonstration F2

Les deux images de `public/demo/` sont de vrais échantillons biométriques issus de
jeux de données de recherche, utilisés uniquement pour la démonstration académique.

| Fichier | Source | Détail |
| --- | --- | --- |
| `visage.png` | Olivetti Faces (AT&T / ORL) | Sujet 0, image 0, recadrée en 64×64 puis agrandie en 256×256. Distribuée via le fichier figshare `5976027`, la même source que `sklearn.datasets.fetch_olivetti_faces`. Usage recherche/académique. |
| `empreinte.png` | SOCOFing (Sokoto Coventry Fingerprint Dataset) | Échantillon `8__M_Right_index_finger.BMP` (empreinte réelle, non altérée), redimensionné en 256×256. Source : [Kaggle SOCOFing](https://www.kaggle.com/datasets/ruizgara/socofing) / [arXiv 1807.10609](https://arxiv.org/abs/1807.10609). Usage recherche/académique. |

## Limites

- Ces images servent à illustrer le parcours F2 (défi, signature, fusion, JWT).
- Le comparateur actuel est un descripteur d'image générique (interface prête pour
  InsightFace/OpenCV). La démonstration réutilise donc le même fichier à
  l'enrôlement et à l'authentification.
- Ne pas réutiliser ces données hors du cadre pédagogique. Pour un déploiement réel,
  remplacer par un jeu de données licencié et supprimer les images brutes après
  extraction des gabarits.
