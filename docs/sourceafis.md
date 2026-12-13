# Comparateur d'empreinte SourceAFIS (Nissrin, avec Aya)

## Principe

L'empreinte est comparée par **SourceAFIS**, une bibliothèque libre (Apache 2.0) de
reconnaissance d'empreintes. Elle extrait les **minuties** de l'empreinte (terminaisons
et bifurcations de crêtes), comme les systèmes AFIS utilisés par la police, puis compare
deux ensembles de minuties en tenant compte des rotations et des déplacements du doigt.

SourceAFIS est écrit en Java ; le backend l'appelle depuis Python avec **JPype**.

## Code (`backend/app/biometrie/empreinte.py`)

| Fonction | Rôle |
| --- | --- |
| `controler_qualite(image)` | refuse une image sans contraste ou floue (`QualiteInsuffisante`) |
| `extraire(image)` | gabarit de minuties d'une capture |
| `creer_gabarit(images)` | gabarit d'enrôlement : un gabarit de minuties par capture (1 à 3 dans F1) |
| `comparer_gabarit(gabarit, capture)` | meilleur score entre la capture et les captures d'enrôlement, dans [0, 1] |
| `vers_octets` / `depuis_octets` | sérialisation du gabarit (en-tête `SAFIS1`) avant chiffrement |

- Score : score SourceAFIS / 80, plafonné à 1. Pour SourceAFIS, un score de 40 correspond
  à environ 0,01 % de fausses acceptations ; le seuil réellement utilisé est fixé par F9.
- La machine virtuelle Java est démarrée une seule fois, au premier appel.
- Si Java ou les bibliothèques manquent, une erreur claire indique quoi installer.

## Installation

1. Java 17 ou plus récent (Temurin 21 conseillé), variable `JAVA_HOME` définie.
2. `pip install -r requirements.txt` (installe JPype1).
3. Depuis `backend/` : `python scripts/installer_sourceafis.py`
   → 14 fichiers .jar dans `backend/lib/sourceafis/` (ignoré par Git), vérifiés par SHA-1.
   Autre dossier : variable `SOURCEAFIS_LIB`.

Docker : le `Dockerfile` installe Java et les .jar dans `/opt/sourceafis`
(`docker compose build backend` après une mise à jour).
CI : `actions/setup-java` puis le même script.

Sans SourceAFIS, les tests s'arrêtent dès le démarrage avec le message d'installation.

## Évaluation

```bash
cd backend
python -m evaluation.evaluer --fvc datasets/fvc2002
```

Résultats et configuration recommandée : `backend/evaluation/resultats/`
(voir `backend/evaluation/LISEZMOI.md`).
