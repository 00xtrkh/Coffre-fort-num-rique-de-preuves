# P2 — Comparateur d'empreinte SourceAFIS (Nissrin, avec Aya)

## Pourquoi

L'évaluation F9 avec le premier comparateur (Gabor + ORB + RANSAC) donnait un EER
empreinte d'environ 30 % sur FVC2002, et la règle « ET » (P1) laissait encore passer
70 % des tentatives « vrai visage + empreinte d'un autre ». Le problème vient du
comparateur : ORB cherche des coins génériques, pas les points propres aux empreintes.

SourceAFIS compare des **minuties** (terminaisons et bifurcations de crêtes), comme les
systèmes AFIS de la police. C'est une bibliothèque libre (Apache 2.0) écrite en Java ;
on l'appelle depuis Python avec **JPype**.

## Organisation du code (`backend/app/biometrie/`)

| Fichier | Rôle |
| --- | --- |
| `empreinte.py` | point d'entrée unique ; choisit le moteur avec `EMPREINTE_MOTEUR` |
| `empreinte_sourceafis.py` | moteur SourceAFIS (par défaut) |
| `empreinte_orb.py` | moteur initial, conservé pour la comparaison avant / après (F9) |

L'interface ne change pas (`extraire`, `creer_gabarit`, `comparer_gabarit`, `vers_octets`,
`depuis_octets`) : F1, F2, F7 et F9 n'ont pas été modifiés.

- Score : score SourceAFIS / 80, plafonné à 1. Pour SourceAFIS, 40 correspond à environ
  0,01 % de fausses acceptations ; le seuil réel est fixé par F9.
- Gabarit : un gabarit de minuties par capture d'enrôlement (1 à 3), meilleur score retenu.
  Sérialisation : en-tête `SAFIS1`, puis chaque gabarit ; le tout est chiffré comme avant.
- Un gabarit créé avec un moteur n'est jamais accepté par l'autre (score 0) :
  **changer de moteur impose de ré-enrôler les empreintes**.

## Installation

1. Java 17 ou plus récent (Temurin 21 conseillé), variable `JAVA_HOME` définie.
2. `pip install -r requirements.txt` (installe JPype1).
3. Depuis `backend/` : `python scripts/installer_sourceafis.py`
   → 14 fichiers .jar dans `backend/lib/sourceafis/` (ignoré par Git), vérifiés par SHA-1.
   Autre dossier : variable `SOURCEAFIS_LIB`.

Docker : le `Dockerfile` installe Java et les .jar dans `/opt/sourceafis`.
CI : `actions/setup-java` + le même script ; `EXIGER_SOURCEAFIS=1` fait échouer les
tests si SourceAFIS n'est pas disponible.

En local, si Java ou les .jar manquent, les tests passent sur le moteur ORB avec un
avertissement (les tests propres à SourceAFIS sont ignorés).

## Évaluation avant / après

```bash
cd backend
python -m evaluation.evaluer --fvc datasets/fvc2002 --moteur-empreinte orb
python -m evaluation.evaluer --fvc datasets/fvc2002 --moteur-empreinte sourceafis
```

Reporter ensuite les six valeurs de `evaluation/resultats/sourceafis/config_recommandee.env`
dans `.env.example` (dont `EMPREINTE_MOTEUR=sourceafis`).
