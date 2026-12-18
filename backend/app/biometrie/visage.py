"""Modalité visage : contrôle qualité, extraction ArcFace (InsightFace) et comparaison.

Utilisation typique :

    from app.biometrie import visage
    from app.biometrie.images import charger_image

    img = charger_image(octets_du_fichier)
    descripteur = visage.extraire(img)               # vecteur de 512 nombres
    score = visage.comparer(gabarit, descripteur)    # similarité cosinus

Le module ne stocke rien : il reçoit des images et renvoie des vecteurs ou des scores.
"""

import os

import cv2
import numpy as np

from .anti_usurpation import ResultatVivacite
from .erreurs import QualiteInsuffisante
from .images import nettete

# Seuils de qualité : valeurs de départ, à ajuster après des essais avec vos webcams.
SCORE_DETECTION_MIN = 0.6   # confiance minimale du détecteur de visage
TAILLE_VISAGE_MIN = 80      # largeur et hauteur minimales du visage, en pixels
NETTETE_MIN = 60.0          # variance du laplacien minimale (visage ramené à 112 x 112)

TAILLE_DESCRIPTEUR = 512

_modele = None


def _charger_modele():
    """Charge le modèle InsightFace une seule fois (téléchargé au premier appel, ~300 Mo)."""
    global _modele
    if _modele is None:
        from insightface.app import FaceAnalysis

        _modele = FaceAnalysis(
            name="buffalo_l",
            root=os.getenv("INSIGHTFACE_ROOT", "~/.insightface"),
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"],
        )
        _modele.prepare(ctx_id=-1, det_size=(640, 640))
    return _modele


def _detecter_visage_unique(image: np.ndarray):
    """Détecte les visages et applique les contrôles de qualité. Renvoie le visage retenu."""
    visages = [
        v for v in _charger_modele().get(image)
        if float(v.det_score) >= SCORE_DETECTION_MIN
    ]
    if len(visages) == 0:
        raise QualiteInsuffisante("Aucun visage détecté")
    if len(visages) > 1:
        raise QualiteInsuffisante("Plusieurs visages détectés : un seul visage doit être visible")

    visage = visages[0]
    x1, y1, x2, y2 = (int(round(c)) for c in visage.bbox)
    if min(x2 - x1, y2 - y1) < TAILLE_VISAGE_MIN:
        raise QualiteInsuffisante("Visage trop petit : rapprochez-vous de la caméra")

    hauteur, largeur = image.shape[:2]
    zone = image[max(y1, 0):min(y2, hauteur), max(x1, 0):min(x2, largeur)]
    # La netteté est mesurée sur le visage ramené à 112 x 112 pixels,
    # pour ne pas dépendre de la distance à la caméra.
    if zone.size == 0 or nettete(cv2.resize(zone, (112, 112))) < NETTETE_MIN:
        raise QualiteInsuffisante("Image du visage trop floue")
    return visage


def controler_qualite(image: np.ndarray) -> None:
    """Lève QualiteInsuffisante si l'image n'est pas exploitable."""
    _detecter_visage_unique(image)


def evaluer_vivant(image: np.ndarray) -> tuple[ResultatVivacite, np.ndarray]:
    """Évalue le vivant et renvoie le descripteur ArcFace de la même détection."""
    from .anti_usurpation import evaluer as evaluer_anti_usurpation

    # Une détection InsightFace sert au crop anti-fraude et à la comparaison ArcFace;
    # cela évite d'exécuter deux fois le détecteur et le réseau d'identité.
    visage = _detecter_visage_unique(image)
    vivacite = evaluer_anti_usurpation(image, visage.bbox)
    descripteur = np.asarray(visage.normed_embedding, dtype=np.float32)
    return vivacite, descripteur


def extraire(image: np.ndarray) -> np.ndarray:
    """Contrôle la qualité puis renvoie le descripteur ArcFace normalisé (512 float32)."""
    visage = _detecter_visage_unique(image)
    return np.asarray(visage.normed_embedding, dtype=np.float32)


def creer_gabarit(images: list[np.ndarray]) -> np.ndarray:
    """Gabarit d'enrôlement : moyenne des descripteurs de plusieurs captures, renormalisée."""
    if not images:
        raise ValueError("Au moins une image est nécessaire pour créer un gabarit")
    moyenne = np.mean([extraire(img) for img in images], axis=0)
    return (moyenne / np.linalg.norm(moyenne)).astype(np.float32)


def comparer(gabarit: np.ndarray, descripteur: np.ndarray) -> float:
    """Similarité cosinus entre -1 et 1 (1 = identique). Les vecteurs sont déjà normalisés."""
    return float(np.dot(gabarit, descripteur))


def vers_octets(descripteur: np.ndarray) -> bytes:
    """Sérialise un descripteur avant chiffrement."""
    return np.asarray(descripteur, dtype=np.float32).tobytes()


def depuis_octets(donnees: bytes) -> np.ndarray:
    """Reconstruit un descripteur après déchiffrement."""
    vecteur = np.frombuffer(donnees, dtype=np.float32)
    if vecteur.size != TAILLE_DESCRIPTEUR:
        raise ValueError("Descripteur visage invalide")
    return vecteur.copy()
