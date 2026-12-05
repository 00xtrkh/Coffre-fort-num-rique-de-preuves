"""Extraction de descripteurs et comparaison biométrique (interface F2).

Les fonctions ci-dessous fournissent un descripteur d'image déterministe qui
implémente le contrat attendu par F2. Le remplacement par InsightFace (visage)
et OpenCV (empreinte) se fait derrière ces mêmes fonctions, sans toucher aux
routes ni à la décision.
"""

from io import BytesIO

import numpy as np
from PIL import Image, UnidentifiedImageError

TAILLE_DESCRIPTEUR = 32


class ErreurBiometrie(ValueError):
    pass


def _descripteur(contenu: bytes, taille: int = TAILLE_DESCRIPTEUR) -> np.ndarray:
    try:
        with Image.open(BytesIO(contenu)) as image:
            image = image.convert("L").resize((taille, taille))
            valeurs = np.asarray(image, dtype=np.float64).reshape(-1)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ErreurBiometrie("Capture illisible") from exc

    valeurs = valeurs - valeurs.mean()
    norme = float(np.linalg.norm(valeurs))
    if norme == 0:
        raise ErreurBiometrie("Capture sans information")
    return (valeurs / norme).astype(np.float32)


def extraire_visage(contenu: bytes) -> np.ndarray:
    return _descripteur(contenu)


def extraire_empreinte(contenu: bytes) -> np.ndarray:
    return _descripteur(contenu)


def comparer(gabarit: np.ndarray, capture: np.ndarray) -> float:
    """Similarité cosinus ramenée dans [0, 1]; 1 signifie identique."""

    if gabarit.shape != capture.shape:
        return 0.0
    similarite = float(np.dot(gabarit, capture))
    similarite = max(-1.0, min(1.0, similarite))
    return (similarite + 1.0) / 2.0


def serialiser(descripteur: np.ndarray) -> bytes:
    return np.asarray(descripteur, dtype=np.float32).tobytes()


def deserialiser(donnees: bytes) -> np.ndarray:
    return np.frombuffer(donnees, dtype=np.float32).copy()
