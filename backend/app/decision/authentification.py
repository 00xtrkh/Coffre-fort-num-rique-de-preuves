"""Fusion des scores et décision d'accès (F2) sur les modalités réelles."""

import os
from dataclasses import dataclass

from ..biometrie.descripteurs import comparer_empreinte, comparer_visage

COMPARATEURS = {
    "VISAGE": comparer_visage,
    "EMPREINTE": comparer_empreinte,
}


@dataclass(frozen=True)
class ResultatAuthentification:
    accepte: bool
    scores: dict[str, float]
    score_fusion: float


def seuil() -> float:
    return float(os.getenv("AUTH_SEUIL", "0.75"))


def _poids() -> dict[str, float]:
    poids = {
        modalite: float(os.getenv(f"AUTH_POIDS_{modalite}", "0.5"))
        for modalite in COMPARATEURS
    }
    total = sum(poids.values())
    if total <= 0:
        raise ValueError("Les poids de fusion doivent être positifs")
    return {modalite: valeur / total for modalite, valeur in poids.items()}


def evaluer(
    gabarits: dict[str, bytes], captures: dict[str, bytes]
) -> ResultatAuthentification:
    """Compare chaque modalité réelle puis fusionne les scores normalisés."""

    scores: dict[str, float] = {}
    for modalite, comparer in COMPARATEURS.items():
        gabarit = gabarits.get(modalite)
        capture = captures.get(modalite)
        if gabarit is None or capture is None:
            scores[modalite] = 0.0
            continue
        scores[modalite] = comparer(gabarit, capture)

    poids = _poids()
    score_fusion = sum(scores[modalite] * poids[modalite] for modalite in COMPARATEURS)
    return ResultatAuthentification(
        accepte=score_fusion >= seuil(),
        scores=scores,
        score_fusion=score_fusion,
    )
