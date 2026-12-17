"""Fusion des scores et décision d'accès (F2) sur les modalités réelles.

Règle « ET » (P1, Nissrin) : un accès n'est accordé que si
  1. le score fusionné atteint AUTH_SEUIL,
  2. ET le score visage atteint AUTH_MIN_VISAGE,
  3. ET le score empreinte atteint AUTH_MIN_EMPREINTE.
Ainsi, un vrai visage ne suffit plus si l'empreinte est celle d'une autre
personne (et inversement). Les trois seuils sont calibrés par l'évaluation F9.
"""

import math
import os
from dataclasses import dataclass

from ..biometrie.descripteurs import comparer_empreinte, comparer_visage
from ..biometrie.erreurs import QualiteInsuffisante

COMPARATEURS = {
    "VISAGE": comparer_visage,
    "EMPREINTE": comparer_empreinte,
}


@dataclass(frozen=True)
class ResultatAuthentification:
    accepte: bool
    scores: dict[str, float]
    score_fusion: float
    # Modalités dont le score est sous leur seuil minimal (vide si aucune).
    modalites_insuffisantes: tuple[str, ...] = ()


def seuil() -> float:
    """Seuil de fusion calibré par F9 ; jamais de repli permissif à 0,75."""
    return float(os.getenv("AUTH_SEUIL", "0.348"))


SEUILS_MINIMAUX_DEFAUT = {"VISAGE": 0.6683, "EMPREINTE": 0.2124}


def seuils_minimaux() -> dict[str, float]:
    """Score minimal exigé pour chaque modalité (règle « ET »).

    En l'absence de variable d'environnement, les valeurs calibrées sont
    utilisées : la règle « ET » n'est donc jamais désactivée silencieusement.
    """
    seuils = {}
    for modalite in COMPARATEURS:
        valeur = float(
            os.getenv(
                f"AUTH_MIN_{modalite}", str(SEUILS_MINIMAUX_DEFAUT[modalite])
            )
        )
        if not 0.0 <= valeur <= 1.0:
            raise ValueError(f"AUTH_MIN_{modalite} doit être compris entre 0 et 1")
        seuils[modalite] = valeur
    return seuils


def decider(scores: dict[str, float], score_fusion: float) -> tuple[bool, tuple[str, ...]]:
    """Règle « ET » : seuil de fusion ET seuil minimal de chaque modalité."""
    minimaux = seuils_minimaux()
    insuffisantes = tuple(
        modalite for modalite in COMPARATEURS if scores.get(modalite, 0.0) < minimaux[modalite]
    )
    return score_fusion >= seuil() and not insuffisantes, insuffisantes


def _poids() -> dict[str, float]:
    poids = {
        modalite: float(os.getenv(f"AUTH_POIDS_{modalite}", "0.5"))
        for modalite in COMPARATEURS
    }
    if any(not math.isfinite(valeur) or valeur < 0 for valeur in poids.values()):
        raise ValueError("Les poids de fusion doivent être finis et positifs ou nuls")
    total = sum(poids.values())
    if not math.isfinite(total) or total <= 0:
        raise ValueError("Les poids de fusion doivent être positifs")
    return {modalite: valeur / total for modalite, valeur in poids.items()}


def evaluer(
    gabarits: dict[str, bytes],
    captures: dict[str, bytes],
    scores_precalcules: dict[str, float] | None = None,
) -> ResultatAuthentification:
    """Compare les modalités, fusionne les scores puis applique la règle « ET ».

    Une modalité déjà analysée peut fournir son score, évitant de relancer ArcFace.
    """

    scores: dict[str, float] = {}
    scores_precalcules = scores_precalcules or {}
    for modalite, comparer in COMPARATEURS.items():
        if modalite in scores_precalcules:
            scores[modalite] = scores_precalcules[modalite]
            continue
        gabarit = gabarits.get(modalite)
        capture = captures.get(modalite)
        if gabarit is None or capture is None:
            scores[modalite] = 0.0
            continue
        try:
            scores[modalite] = comparer(gabarit, capture)
        except QualiteInsuffisante as exc:
            raise QualiteInsuffisante(f"{modalite} : {exc}") from exc

    poids = _poids()
    score_fusion = sum(scores[modalite] * poids[modalite] for modalite in COMPARATEURS)
    accepte, insuffisantes = decider(scores, score_fusion)
    return ResultatAuthentification(
        accepte=accepte,
        scores=scores,
        score_fusion=score_fusion,
        modalites_insuffisantes=insuffisantes,
    )
