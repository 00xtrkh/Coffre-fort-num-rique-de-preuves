"""Conversion des fichiers reçus en images utilisables par OpenCV.

Les images restent en mémoire : rien n'est écrit sur le disque.
"""

import cv2
import numpy as np

from .erreurs import QualiteInsuffisante


def charger_image(octets: bytes) -> np.ndarray:
    """Transforme le contenu d'un fichier image (JPEG, PNG, BMP...) en image BGR."""
    if not octets:
        raise QualiteInsuffisante("Image vide")
    tableau = np.frombuffer(octets, dtype=np.uint8)
    image = cv2.imdecode(tableau, cv2.IMREAD_COLOR)
    if image is None:
        raise QualiteInsuffisante("Image illisible ou format non supporté")
    return image


def nettete(image: np.ndarray) -> float:
    """Netteté mesurée par la variance du laplacien (plus c'est grand, plus c'est net)."""
    gris = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())
