"""Détection passive des présentations faciales avec MiniFASNet-V2 (ONNX).

La classe 1 indique un visage réel; les classes 0 et 2 indiquent des attaques.
Cette vérification complète ArcFace : elle ne reconnaît pas l'identité de l'agent.
"""

import os
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

TAILLE_ENTREE = (80, 80)
ECHELLE_RECADRAGE = 2.7
CHEMIN_MODELE_DEFAUT = Path(__file__).resolve().parents[2] / "models" / "minifasnet-v2.onnx"

_verrou = threading.Lock()
_session = None
_nom_entree = None
_nom_sortie = None


class ModeleAntiUsurpationIndisponible(RuntimeError):
    """Le modèle ONNX ou son runtime n'est pas disponible/configuré correctement."""


@dataclass(frozen=True)
class ResultatVivacite:
    score_attaque_0: float
    score_vivant: float
    score_attaque_2: float
    seuil_vivant: float

    @property
    def accepte(self) -> bool:
        """Le visage ne passe que si la probabilité de la classe réelle atteint le seuil."""
        return self.score_vivant >= self.seuil_vivant


def est_active() -> bool:
    """Le mode désactivable sert aux suites de tests hors parcours biométrique réel.

    En développement et dans Docker, P3 est actif par défaut. Ne pas le désactiver
    dans un déploiement qui prétend vérifier le vivant.
    """
    return os.getenv("FACE_LIVENESS_ENABLED", "true").strip().lower() not in {
        "0", "false", "no", "off"
    }


def _seuil_vivant() -> float:
    try:
        seuil = float(os.getenv("FACE_LIVENESS_MIN_SCORE", "0.5"))
    except ValueError as exc:
        raise ModeleAntiUsurpationIndisponible(
            "FACE_LIVENESS_MIN_SCORE doit être un nombre entre 0 et 1"
        ) from exc
    if not 0.0 <= seuil <= 1.0:
        raise ModeleAntiUsurpationIndisponible(
            "FACE_LIVENESS_MIN_SCORE doit être compris entre 0 et 1"
        )
    return seuil


def _charger_session():
    """Charge une seule session ONNX en imposant le fournisseur CPU."""
    global _session, _nom_entree, _nom_sortie
    if _session is not None:
        return _session
    with _verrou:
        if _session is not None:
            return _session
        chemin = Path(os.getenv("FACE_LIVENESS_MODEL", str(CHEMIN_MODELE_DEFAUT)))
        if not chemin.is_file():
            raise ModeleAntiUsurpationIndisponible(
                f"Modèle MiniFASNet introuvable : {chemin}"
            )
        try:
            import onnxruntime as ort

            session = ort.InferenceSession(
                str(chemin), providers=["CPUExecutionProvider"]
            )
            entrees = session.get_inputs()
            sorties = session.get_outputs()
            if len(entrees) != 1 or len(sorties) != 1:
                raise ValueError("Le modèle doit avoir une entrée et une sortie")
            _nom_entree = entrees[0].name
            _nom_sortie = sorties[0].name
            _session = session
        except Exception as exc:
            raise ModeleAntiUsurpationIndisponible(
                f"Impossible de charger le modèle MiniFASNet : {exc}"
            ) from exc
    return _session


def _recadrer_visage(image: np.ndarray, boite: np.ndarray) -> np.ndarray:
    """Reproduit le crop MiniFASNet : boîte agrandie autour du visage, puis 80x80."""
    hauteur, largeur = image.shape[:2]
    x1, y1, x2, y2 = (float(coord) for coord in boite)
    largeur_visage, hauteur_visage = x2 - x1, y2 - y1
    if largeur_visage <= 0 or hauteur_visage <= 0:
        raise ValueError("Boîte du visage invalide pour MiniFASNet")

    # L'échelle est plafonnée par les bords de l'image pour ne pas créer de pixels
    # artificiels autour de la capture.
    echelle = min(
        (hauteur - 1) / hauteur_visage,
        (largeur - 1) / largeur_visage,
        ECHELLE_RECADRAGE,
    )
    centre_x, centre_y = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    demi_largeur = largeur_visage * echelle / 2.0
    demi_hauteur = hauteur_visage * echelle / 2.0
    gauche = max(0, int(centre_x - demi_largeur))
    haut = max(0, int(centre_y - demi_hauteur))
    droite = min(largeur, int(centre_x + demi_largeur) + 1)
    bas = min(hauteur, int(centre_y + demi_hauteur) + 1)
    recadrage = image[haut:bas, gauche:droite]
    if recadrage.size == 0:
        raise ValueError("Recadrage du visage vide pour MiniFASNet")
    return cv2.resize(recadrage, TAILLE_ENTREE, interpolation=cv2.INTER_LINEAR)


def evaluer(image_bgr: np.ndarray, boite_visage: np.ndarray) -> ResultatVivacite:
    """Retourne les scores MiniFASNet pour une image BGR et une boîte XYXY.

    Le modèle livré attend un crop BGR 80x80, ramené dans [0, 1], au format NCHW.
    Le softmax convertit ses trois logits en scores comparables entre les classes.
    """
    if image_bgr is None or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("MiniFASNet attend une image couleur BGR")

    session = _charger_session()
    crop = _recadrer_visage(image_bgr, boite_visage)
    entree = np.transpose(crop.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
    logits = np.asarray(
        session.run([_nom_sortie], {_nom_entree: entree})[0], dtype=np.float64
    ).reshape(-1)
    if logits.size != 3 or not np.all(np.isfinite(logits)):
        raise ModeleAntiUsurpationIndisponible(
            "Sortie MiniFASNet invalide : trois scores finis sont attendus"
        )
    logits -= np.max(logits)
    probabilites = np.exp(logits)
    probabilites /= probabilites.sum()
    return ResultatVivacite(
        # Convention du modèle amont : classe 1 = visage réel; 0 et 2 = attaques.
        score_attaque_0=float(probabilites[0]),
        score_vivant=float(probabilites[1]),
        score_attaque_2=float(probabilites[2]),
        seuil_vivant=_seuil_vivant(),
    )
