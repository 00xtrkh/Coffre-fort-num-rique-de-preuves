"""Adaptateurs entre les octets de l'API F2 et le module biométrie réel.

Les fonctions exposent des signatures simples (octets -> descripteur / score)
utilisées par ``decision/authentification.py`` et par l'enrôlement de démo.
Le contrôle qualité lève ``QualiteInsuffisante`` (erreur d'acquisition, FTA).
"""

import numpy as np

from . import empreinte, visage
from .empreinte import DescripteurEmpreinte
from .erreurs import QualiteInsuffisante
from .images import charger_image

__all__ = [
    "QualiteInsuffisante",
    "extraire_visage",
    "extraire_empreinte",
    "serialiser_visage",
    "deserialiser_visage",
    "serialiser_empreinte",
    "deserialiser_empreinte",
    "creer_gabarit_visage",
    "creer_gabarit_empreinte",
    "comparer_visage",
    "comparer_empreinte",
]


def extraire_visage(contenu: bytes) -> np.ndarray:
    return visage.extraire(charger_image(contenu))


def extraire_empreinte(contenu: bytes) -> DescripteurEmpreinte:
    return empreinte.extraire(charger_image(contenu))


def serialiser_visage(descripteur: np.ndarray) -> bytes:
    return visage.vers_octets(descripteur)


def deserialiser_visage(donnees: bytes) -> np.ndarray:
    return visage.depuis_octets(donnees)


def serialiser_empreinte(gabarit: list[DescripteurEmpreinte]) -> bytes:
    return empreinte.vers_octets(gabarit)


def deserialiser_empreinte(donnees: bytes) -> list[DescripteurEmpreinte]:
    return empreinte.depuis_octets(donnees)


def creer_gabarit_visage(contenu: bytes) -> bytes:
    """Enrôlement visage à partir d'une capture, prêt à chiffrer."""
    image = charger_image(contenu)
    return visage.vers_octets(visage.creer_gabarit([image]))


def creer_gabarit_empreinte(contenu: bytes) -> bytes:
    """Enrôlement empreinte à partir d'une capture, prêt à chiffrer."""
    image = charger_image(contenu)
    return empreinte.vers_octets(empreinte.creer_gabarit([image]))


def comparer_visage(gabarit: bytes, capture: bytes) -> float:
    """Similarité cosinus ArcFace ramenée dans [0, 1] (1 = identique)."""

    descripteur = extraire_visage(capture)
    reference = deserialiser_visage(gabarit)
    return (visage.comparer(reference, descripteur) + 1.0) / 2.0


def comparer_empreinte(gabarit: bytes, capture: bytes) -> float:
    """Meilleur score ORB/RANSAC entre la capture et le gabarit, dans [0, 1]."""

    descripteur = extraire_empreinte(capture)
    reference = deserialiser_empreinte(gabarit)
    return empreinte.comparer_gabarit(reference, descripteur)
