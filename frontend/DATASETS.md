# Jeu de démonstration F2

Les deux images de `public/demo/` sont de vrais échantillons biométriques issus de
jeux de données de recherche, utilisés uniquement pour la démonstration académique.

| Fichier | Source | Détail |
| --- | --- | --- |
| `visage.png` | Labeled Faces in the Wild (LFW) | Photo alignée 250×250 (même personne que `backend/tests/fixtures/visage_a1.jpg`). Détectée par le modèle ArcFace du projet. Usage recherche/académique. |
| `empreinte.png` | SOCOFing (Sokoto Coventry Fingerprint Dataset) | Échantillon `8__M_Right_index_finger.BMP` (empreinte réelle, non altérée), redimensionné en 256×256. Source : [Kaggle SOCOFing](https://www.kaggle.com/datasets/ruizgara/socofing) / [arXiv 1807.10609](https://arxiv.org/abs/1807.10609). Usage recherche/académique. |

## Limites

- Ces images servent à illustrer le parcours F2 (défi, signature, fusion, JWT).
- Le visage est comparé avec **InsightFace/ArcFace** et l'empreinte avec
  **OpenCV (Gabor + ORB + RANSAC)**. La démonstration réutilise le même fichier à
  l'enrôlement et à l'authentification ; avec des captures différentes de la même
  personne, le score baisse naturellement et le seuil doit être calibré (F9).
- Ne pas réutiliser ces données hors du cadre pédagogique. Pour un déploiement réel,
  remplacer par un jeu de données licencié et supprimer les images brutes après
  extraction des gabarits.
