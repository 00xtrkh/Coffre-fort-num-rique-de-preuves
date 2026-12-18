"""Modalité empreinte : contrôle qualité, extraction des minuties et comparaison (SourceAFIS).

SourceAFIS (bibliothèque Java libre, https://sourceafis.machinezoo.com) extrait les
minuties de l'empreinte (terminaisons et bifurcations de crêtes) et compare deux
ensembles de minuties. Il est appelé depuis Python grâce à JPype.

Prérequis :
- Java 17 ou plus récent (JAVA_HOME défini) ;
- les fichiers .jar de SourceAFIS et de ses dépendances dans backend/lib/sourceafis/
  (ou dans le dossier indiqué par la variable SOURCEAFIS_LIB).

Le module ne stocke rien : il reçoit des images et renvoie des gabarits ou des scores.
"""

import os
import struct
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .erreurs import QualiteInsuffisante
from .images import nettete

DOSSIER_JARS = Path(
    os.getenv("SOURCEAFIS_LIB", Path(__file__).resolve().parents[2] / "lib" / "sourceafis")
)
DPI = 500                 # résolution des capteurs (FVC2002 DB1/DB3 : 500 dpi)
CONTRASTE_MIN = 20.0      # écart-type minimal des niveaux de gris
NETTETE_MIN = 15.0        # variance du laplacien minimale
SCORE_REFERENCE = 80.0    # score SourceAFIS ramené à 1 (40 ≈ 0,01 % de fausses acceptations)
MAGIQUE = b"SAFIS1"       # en-tête des gabarits sérialisés

_verrou = threading.Lock()
_java = None


class SourceAfisIndisponible(RuntimeError):
    """Java ou les bibliothèques SourceAFIS sont absents."""


@dataclass(frozen=True)
class DescripteurEmpreinte:
    gabarit: bytes  # gabarit SourceAFIS sérialisé (minuties)


def _classes():
    """Démarre la machine virtuelle Java une seule fois et renvoie les classes utiles."""
    global _java
    if _java is not None:
        return _java
    with _verrou:
        if _java is not None:
            return _java
        jars = sorted(str(chemin) for chemin in DOSSIER_JARS.glob("*.jar"))
        if not jars:
            raise SourceAfisIndisponible(
                f"Aucun fichier .jar SourceAFIS dans {DOSSIER_JARS} (voir docs/sourceafis.md)"
            )
        try:
            import jpype

            if not jpype.isJVMStarted():
                jpype.startJVM(classpath=jars, convertStrings=False)
            # JClass évite le scanner de paquets jpype.imports, qui traite mal les
            # URL de JAR quand le chemin Windows du projet contient des espaces.
            FingerprintImage = jpype.JClass(
                "com.machinezoo.sourceafis.FingerprintImage"
            )
            FingerprintImageOptions = jpype.JClass(
                "com.machinezoo.sourceafis.FingerprintImageOptions"
            )
            FingerprintMatcher = jpype.JClass(
                "com.machinezoo.sourceafis.FingerprintMatcher"
            )
            FingerprintTemplate = jpype.JClass(
                "com.machinezoo.sourceafis.FingerprintTemplate"
            )
        except SourceAfisIndisponible:
            raise
        except Exception as exc:  # JVM introuvable, jar manquant...
            raise SourceAfisIndisponible(f"SourceAFIS indisponible : {exc}") from exc
        _java = {
            "jpype": jpype,
            "image": FingerprintImage,
            "options": FingerprintImageOptions,
            "matcher": FingerprintMatcher,
            "template": FingerprintTemplate,
        }
        return _java


def disponible() -> bool:
    try:
        _classes()
        return True
    except SourceAfisIndisponible:
        return False


def _en_gris(image: np.ndarray) -> np.ndarray:
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def controler_qualite(image: np.ndarray) -> None:
    """Lève QualiteInsuffisante si l'empreinte n'est pas exploitable."""
    gris = _en_gris(image)
    if float(gris.std()) < CONTRASTE_MIN:
        raise QualiteInsuffisante("Contraste de l'empreinte insuffisant")
    if nettete(gris) < NETTETE_MIN:
        raise QualiteInsuffisante("Image de l'empreinte trop floue")


def _template_java(donnees: bytes):
    java = _classes()
    return java["template"](java["jpype"].JArray(java["jpype"].JByte)(donnees))


def extraire(image: np.ndarray) -> DescripteurEmpreinte:
    """Contrôle la qualité puis extrait les minuties avec SourceAFIS."""
    controler_qualite(image)
    java = _classes()
    gris = np.ascontiguousarray(_en_gris(image), dtype=np.uint8)
    hauteur, largeur = gris.shape
    pixels = java["jpype"].JArray(java["jpype"].JByte)(gris.tobytes())
    options = java["options"]().dpi(float(DPI))
    try:
        template = java["template"](java["image"](largeur, hauteur, pixels, options))
    except Exception as exc:
        raise QualiteInsuffisante(f"Minuties impossibles à extraire : {exc}") from exc
    return DescripteurEmpreinte(gabarit=bytes(template.toByteArray()))


def comparer(a: DescripteurEmpreinte, b: DescripteurEmpreinte) -> float:
    """Score entre 0 et 1 (score SourceAFIS / SCORE_REFERENCE, plafonné à 1)."""
    java = _classes()
    score = float(java["matcher"](_template_java(a.gabarit)).match(_template_java(b.gabarit)))
    return min(1.0, score / SCORE_REFERENCE)


def creer_gabarit(images: list[np.ndarray]) -> list[DescripteurEmpreinte]:
    """Gabarit d'enrôlement : un gabarit de minuties par capture (1 à 3 dans F1)."""
    if not images:
        raise ValueError("Au moins une image est nécessaire pour créer un gabarit")
    return [extraire(image) for image in images]


def comparer_gabarit(gabarit: list[DescripteurEmpreinte], descripteur: DescripteurEmpreinte) -> float:
    """Meilleur score entre la capture et chacune des captures d'enrôlement."""
    java = _classes()
    matcher = java["matcher"](_template_java(descripteur.gabarit))
    meilleur = max(float(matcher.match(_template_java(element.gabarit))) for element in gabarit)
    return min(1.0, meilleur / SCORE_REFERENCE)


def vers_octets(gabarit: list[DescripteurEmpreinte]) -> bytes:
    """Sérialise un gabarit : en-tête, nombre de captures, puis (longueur, octets) de chacune."""
    morceaux = [MAGIQUE, struct.pack(">B", len(gabarit))]
    for element in gabarit:
        morceaux.append(struct.pack(">I", len(element.gabarit)))
        morceaux.append(element.gabarit)
    return b"".join(morceaux)


def depuis_octets(donnees: bytes) -> list[DescripteurEmpreinte]:
    """Reconstruit un gabarit sérialisé par vers_octets."""
    if not donnees.startswith(MAGIQUE):
        raise ValueError("Format de gabarit d'empreinte inconnu : ré-enrôler l'agent")
    position = len(MAGIQUE)
    (nombre,) = struct.unpack_from(">B", donnees, position)
    position += 1
    gabarit = []
    for _ in range(nombre):
        (taille,) = struct.unpack_from(">I", donnees, position)
        position += 4
        gabarit.append(DescripteurEmpreinte(gabarit=bytes(donnees[position:position + taille])))
        position += taille
    if position != len(donnees):
        raise ValueError("Gabarit d'empreinte SourceAFIS corrompu")
    return gabarit
