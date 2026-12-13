"""F9 : calcul des taux d'erreur biométriques (Nissrin).

Convention de l'application : un essai est ACCEPTÉ si score >= seuil.

- FAR (False Acceptance Rate) : part des imposteurs acceptés à tort ;
- FRR (False Rejection Rate) : part des vrais utilisateurs refusés à tort ;
- EER (Equal Error Rate) : point où FAR = FRR.

Uniquement NumPy : ces fonctions sont testées dans la CI.
"""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Courbe:
    seuils: np.ndarray
    far: np.ndarray
    frr: np.ndarray


def taux(authentiques, imposteurs, seuil: float) -> tuple[float, float]:
    """(FAR, FRR) pour un seuil donné."""
    authentiques = np.asarray(authentiques, dtype=float)
    imposteurs = np.asarray(imposteurs, dtype=float)
    if authentiques.size == 0 or imposteurs.size == 0:
        raise ValueError("Il faut au moins un score authentique et un score imposteur")
    far = float(np.mean(imposteurs >= seuil))
    frr = float(np.mean(authentiques < seuil))
    return far, frr


def courbe(authentiques, imposteurs) -> Courbe:
    """FAR et FRR pour tous les seuils utiles (chaque score observé, plus les bornes)."""
    authentiques = np.asarray(authentiques, dtype=float)
    imposteurs = np.asarray(imposteurs, dtype=float)
    tous = np.concatenate([authentiques, imposteurs])
    seuils = np.unique(np.concatenate([tous, [tous.min() - 1e-9, tous.max() + 1e-9]]))
    far = np.array([np.mean(imposteurs >= s) for s in seuils])
    frr = np.array([np.mean(authentiques < s) for s in seuils])
    return Courbe(seuils=seuils, far=far, frr=frr)


def eer(authentiques, imposteurs) -> tuple[float, float]:
    """(EER, seuil correspondant). L'EER est la moyenne de FAR et FRR au point le plus proche."""
    c = courbe(authentiques, imposteurs)
    i = int(np.argmin(np.abs(c.far - c.frr)))
    return float((c.far[i] + c.frr[i]) / 2), float(c.seuils[i])


def seuil_pour_far(authentiques, imposteurs, far_max: float) -> float:
    """Seuil le plus bas dont le FAR ne dépasse pas far_max (donc FRR le plus bas possible).

    Le seuil est placé au milieu de l'intervalle entre deux scores observés :
    mêmes FAR et FRR sur les données de réglage, mais une marge de chaque côté
    pour les nouvelles données (sinon il collerait au plus petit score authentique).
    """
    c = courbe(authentiques, imposteurs)
    k = int(np.where(c.far <= far_max)[0][0])
    if k == 0:
        return float(c.seuils[0])
    return float((c.seuils[k - 1] + c.seuils[k]) / 2)


def seuil_pour_frr(authentiques, imposteurs, frr_max: float) -> float:
    """Seuil le plus haut dont le FRR ne dépasse pas frr_max (rejette le plus d'imposteurs).

    Placé au milieu de l'intervalle avec le score observé juste en dessous : mêmes
    FAR/FRR sur les données de réglage, avec une marge pour les nouvelles données.
    """
    c = courbe(authentiques, imposteurs)
    k = int(np.where(c.frr <= frr_max)[0][-1])
    if k == 0:
        return float(c.seuils[0])
    return float((c.seuils[k - 1] + c.seuils[k]) / 2)


def taux_acceptation_et(
    scores_visage, scores_empreinte, poids_visage: float,
    seuil: float, min_visage: float, min_empreinte: float,
) -> float:
    """Part des essais acceptés par la règle « ET » de l'application :
    score fusionné >= seuil ET visage >= min_visage ET empreinte >= min_empreinte."""
    v = np.asarray(scores_visage, dtype=float)
    e = np.asarray(scores_empreinte, dtype=float)
    if v.size == 0:
        return 0.0
    acceptes = (fusion(v, e, poids_visage) >= seuil) & (v >= min_visage) & (e >= min_empreinte)
    return float(np.mean(acceptes))


def fusion(scores_visage, scores_empreinte, poids_visage: float) -> np.ndarray:
    """Même règle que l'application (decision/authentification.py) : somme pondérée."""
    return poids_visage * np.asarray(scores_visage) + (1 - poids_visage) * np.asarray(
        scores_empreinte
    )


def meilleur_poids(
    auth_visage, auth_empreinte, imp_visage, imp_empreinte,
    pas: float = 0.05, minimum: float = 0.1,
) -> tuple[float, float]:
    """Poids du visage qui minimise l'EER de la fusion. Renvoie (poids, EER).

    Le poids reste entre `minimum` et 1 - `minimum` : les deux modalités comptent
    toujours (sinon le système ne serait plus multimodal). En cas d'égalité d'EER,
    on garde le poids le plus proche de 0,5 (fusion la plus équilibrée).
    """
    candidats = []
    for w in np.round(np.arange(minimum, 1.0 - minimum + 1e-9, pas), 4):
        valeur, _ = eer(
            fusion(auth_visage, auth_empreinte, w), fusion(imp_visage, imp_empreinte, w)
        )
        candidats.append((round(valeur, 12), abs(float(w) - 0.5), float(w)))
    valeur, _, w = min(candidats)
    return w, valeur


def borne_superieure_95(erreurs: int, essais: int) -> float:
    """Taux d'erreur maximal plausible (95 %) quand on observe `erreurs` sur `essais`.

    Avec 0 erreur observée, le vrai taux n'est pas 0 : on utilise la « règle de trois »
    (3 / essais). Sinon, borne supérieure de l'intervalle de Wilson.
    """
    if essais <= 0:
        raise ValueError("Il faut au moins un essai")
    if erreurs == 0:
        return min(1.0, 3.0 / essais)
    z = 1.96
    p = erreurs / essais
    centre = p + z * z / (2 * essais)
    marge = z * np.sqrt(p * (1 - p) / essais + z * z / (4 * essais * essais))
    return float(min(1.0, (centre + marge) / (1 + z * z / essais)))
