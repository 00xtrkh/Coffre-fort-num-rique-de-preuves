"""Modalité empreinte : point d'entrée unique, quel que soit le moteur (P2, Nissrin).

Deux moteurs ont la même interface :
- « sourceafis » (par défaut) : minuties + comparaison SourceAFIS (empreinte_sourceafis.py) ;
- « orb » : version initiale Gabor + ORB + RANSAC (empreinte_orb.py), conservée pour
  la comparaison avant / après de l'évaluation F9.

Le moteur se choisit avec la variable d'environnement EMPREINTE_MOTEUR.
Le reste de l'application (F1, F2, F7, F9) appelle seulement les fonctions ci-dessous.

Les gabarits sérialisés portent la marque de leur moteur : un gabarit créé avec un
moteur n'est jamais comparé avec l'autre (score 0, donc refus) — il faut ré-enrôler.
"""

import os
from typing import Any

import numpy as np

from . import empreinte_orb, empreinte_sourceafis

MOTEURS = {"sourceafis": empreinte_sourceafis, "orb": empreinte_orb}

# Type exposé pour les annotations (descripteur de l'un ou l'autre moteur).
DescripteurEmpreinte = Any


def nom_moteur() -> str:
    nom = os.getenv("EMPREINTE_MOTEUR", "sourceafis").strip().lower()
    if nom not in MOTEURS:
        raise ValueError(f"EMPREINTE_MOTEUR inconnu : {nom} (valeurs : {', '.join(MOTEURS)})")
    return nom


def moteur():
    return MOTEURS[nom_moteur()]


def controler_qualite(image: np.ndarray) -> None:
    moteur().controler_qualite(image)


def extraire(image: np.ndarray):
    return moteur().extraire(image)


def comparer(a, b) -> float:
    if type(a) is not type(b):
        return 0.0
    return _module_de(a).comparer(a, b)


def creer_gabarit(images: list[np.ndarray]) -> list:
    return moteur().creer_gabarit(images)


def comparer_gabarit(gabarit: list, descripteur) -> float:
    """Meilleur score dans [0, 1] ; 0 si le gabarit vient d'un autre moteur."""
    if not gabarit or any(type(element) is not type(descripteur) for element in gabarit):
        return 0.0
    return _module_de(descripteur).comparer_gabarit(gabarit, descripteur)


def vers_octets(gabarit: list) -> bytes:
    if not gabarit:
        raise ValueError("Gabarit vide")
    return _module_de(gabarit[0]).vers_octets(gabarit)


def depuis_octets(donnees: bytes) -> list:
    """Reconnaît le moteur d'origine grâce à l'en-tête du gabarit sérialisé."""
    if donnees.startswith(empreinte_sourceafis.MAGIQUE):
        return empreinte_sourceafis.depuis_octets(donnees)
    return empreinte_orb.depuis_octets(donnees)


def _module_de(descripteur):
    if isinstance(descripteur, empreinte_sourceafis.DescripteurEmpreinte):
        return empreinte_sourceafis
    return empreinte_orb
