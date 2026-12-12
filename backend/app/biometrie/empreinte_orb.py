"""Moteur d'empreinte « ORB » (version initiale, conservée pour la comparaison avant / après).

Contrôle qualité, rehaussement (Gabor), points clés ORB et comparaison RANSAC.
Choisi avec EMPREINTE_MOTEUR=orb ; le moteur par défaut est SourceAFIS (empreinte_sourceafis.py).

Utilisation typique :

    from app.biometrie import empreinte_orb as empreinte
    from app.biometrie.images import charger_image

    img = charger_image(octets_du_fichier)
    descripteur = empreinte.extraire(img)
    score = empreinte.comparer_gabarit(gabarit, descripteur)   # entre 0 et 1

Le gabarit d'une empreinte est une LISTE de descripteurs (un par capture d'enrôlement) :
on ne peut pas faire la moyenne d'ensembles de points ORB de tailles différentes,
on garde donc le meilleur score parmi les captures.
"""

import io
from dataclasses import dataclass

import cv2
import numpy as np

from .erreurs import QualiteInsuffisante
from .images import nettete

# Paramètres : valeurs de départ, à calibrer pendant l'évaluation (F9).
COTE_MIN = 300            # les petites images (SOCOFing) sont agrandies jusqu'à ce côté minimal
CONTRASTE_MIN = 20.0      # écart-type minimal des niveaux de gris
NETTETE_MIN = 15.0        # variance du laplacien minimale
POINTS_MIN = 30           # nombre minimal de points ORB
RATIO_LOWE = 0.75         # filtre des correspondances ambiguës
N_REFERENCE = 40          # nombre de correspondances cohérentes donnant un score de 1


@dataclass
class DescripteurEmpreinte:
    points: np.ndarray        # positions (N x 2, float32)
    descripteurs: np.ndarray  # descripteurs ORB binaires (N x 32, uint8)


def _en_gris(image: np.ndarray) -> np.ndarray:
    gris = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    cote = min(gris.shape[:2])
    if cote < COTE_MIN:
        facteur = COTE_MIN / cote
        gris = cv2.resize(gris, None, fx=facteur, fy=facteur, interpolation=cv2.INTER_CUBIC)
    return gris


def controler_qualite(image: np.ndarray) -> None:
    """Lève QualiteInsuffisante si l'empreinte n'est pas exploitable."""
    gris = _en_gris(image)
    if float(gris.std()) < CONTRASTE_MIN:
        raise QualiteInsuffisante("Contraste de l'empreinte insuffisant")
    if nettete(gris) < NETTETE_MIN:
        raise QualiteInsuffisante("Image de l'empreinte trop floue")


def rehausser(gris: np.ndarray) -> np.ndarray:
    """Renforce les crêtes : égalisation CLAHE puis banc de 8 filtres de Gabor."""
    img = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gris)
    img = img.astype(np.float32) / 255.0
    reponses = []
    for theta in np.arange(0, np.pi, np.pi / 8):
        noyau = cv2.getGaborKernel((21, 21), 4.0, theta, 10.0, 0.5, 0, ktype=cv2.CV_32F)
        reponses.append(cv2.filter2D(img, cv2.CV_32F, noyau))
    rehaussee = np.max(reponses, axis=0)
    return cv2.normalize(rehaussee, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)


def extraire(image: np.ndarray) -> DescripteurEmpreinte:
    """Contrôle la qualité, rehausse l'image et extrait les points ORB."""
    controler_qualite(image)
    rehaussee = rehausser(_en_gris(image))
    orb = cv2.ORB_create(nfeatures=800)
    points_cles, descripteurs = orb.detectAndCompute(rehaussee, None)
    if descripteurs is None or len(points_cles) < POINTS_MIN:
        raise QualiteInsuffisante("Pas assez de détails exploitables dans l'empreinte")
    points = np.float32([p.pt for p in points_cles])
    return DescripteurEmpreinte(points=points, descripteurs=descripteurs)


def comparer(a: DescripteurEmpreinte, b: DescripteurEmpreinte) -> float:
    """Score entre 0 et 1 : part de correspondances géométriquement cohérentes (RANSAC)."""
    paires = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(a.descripteurs, b.descripteurs, k=2)
    bonnes = [p[0] for p in paires if len(p) == 2 and p[0].distance < RATIO_LOWE * p[1].distance]
    if len(bonnes) < 4:
        return 0.0
    source = a.points[[m.queryIdx for m in bonnes]]
    cible = b.points[[m.trainIdx for m in bonnes]]
    _, masque = cv2.estimateAffinePartial2D(
        source, cible, method=cv2.RANSAC, ransacReprojThreshold=8.0
    )
    coherentes = int(masque.sum()) if masque is not None else 0
    return min(1.0, coherentes / N_REFERENCE)


def creer_gabarit(images: list[np.ndarray]) -> list[DescripteurEmpreinte]:
    """Gabarit d'enrôlement : un descripteur par capture."""
    if not images:
        raise ValueError("Au moins une image est nécessaire pour créer un gabarit")
    return [extraire(img) for img in images]


def comparer_gabarit(gabarit: list[DescripteurEmpreinte], descripteur: DescripteurEmpreinte) -> float:
    """Meilleur score entre la capture et chacune des captures d'enrôlement."""
    return max(comparer(element, descripteur) for element in gabarit)


def vers_octets(gabarit: list[DescripteurEmpreinte]) -> bytes:
    """Sérialise un gabarit avant chiffrement (archive NumPy, commence par « PK »)."""
    tampon = io.BytesIO()
    tableaux = {}
    for i, element in enumerate(gabarit):
        tableaux[f"points_{i}"] = element.points
        tableaux[f"descripteurs_{i}"] = element.descripteurs
    np.savez(tampon, **tableaux)
    return tampon.getvalue()


def depuis_octets(donnees: bytes) -> list[DescripteurEmpreinte]:
    """Reconstruit un gabarit après déchiffrement."""
    with np.load(io.BytesIO(donnees), allow_pickle=False) as archive:
        nombre = len(archive.files) // 2
        return [
            DescripteurEmpreinte(
                points=archive[f"points_{i}"], descripteurs=archive[f"descripteurs_{i}"]
            )
            for i in range(nombre)
        ]
