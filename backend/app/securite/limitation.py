"""Limitation de débit en mémoire pour les routes sensibles.

Le backend tourne avec un seul worker Uvicorn et derrière Nginx : l'adresse
cliente réelle est transmise par l'en-tête ``X-Real-IP`` (écrasé par le proxy).
Les limites sont configurables par variables d'environnement
``RATE_LIMIT_<PORTEE>_MAX`` et ``RATE_LIMIT_<PORTEE>_FENETRE`` (secondes).
Une valeur ``MAX`` <= 0 désactive la limite correspondante.
"""

import hashlib
import math
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status


class LimiteurFenetreGlissante:
    def __init__(self) -> None:
        self._evenements: dict[str, deque[float]] = defaultdict(deque)
        self._verrou = threading.Lock()

    def autoriser(
        self, cle: str, max_requetes: int, fenetre_secondes: int
    ) -> tuple[bool, int]:
        maintenant = time.monotonic()
        debut_fenetre = maintenant - fenetre_secondes
        with self._verrou:
            evenements = self._evenements[cle]
            while evenements and evenements[0] <= debut_fenetre:
                evenements.popleft()
            if len(evenements) >= max_requetes:
                reste = max(0.0, fenetre_secondes - (maintenant - evenements[0]))
                return False, max(1, math.ceil(reste))
            evenements.append(maintenant)
            if len(self._evenements) > 4096:
                self._nettoyer(maintenant, debut_fenetre)
            return True, 0

    def _nettoyer(self, maintenant: float, debut_fenetre: float) -> None:
        # Appelé sous verrou. Évite qu'un attaquant fasse croître le dictionnaire
        # en faisant varier l'en-tête X-Real-IP.
        vides = [
            cle
            for cle, evenements in self._evenements.items()
            if not evenements or evenements[-1] <= debut_fenetre
        ]
        for cle in vides:
            self._evenements.pop(cle, None)

    def reinitialiser(self) -> None:
        with self._verrou:
            self._evenements.clear()


_limiteur = LimiteurFenetreGlissante()


def reinitialiser_limiteur() -> None:
    _limiteur.reinitialiser()


def _entier_env(nom: str, defaut: int) -> int:
    brut = os.getenv(nom)
    if brut is None or brut == "":
        return defaut
    try:
        return int(brut)
    except ValueError as exc:
        raise RuntimeError(f"{nom} doit être un entier") from exc


def _adresse_cliente(request: Request) -> str:
    reelle = request.headers.get("x-real-ip")
    if reelle:
        return reelle.strip()[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "inconnue"


def _refuser_limite(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Trop de requêtes, réessayez plus tard",
        headers={"Retry-After": str(retry_after)},
    )


def limiter(
    portee: str, max_defaut: int, fenetre_defaut_secondes: int
) -> Callable[[Request], None]:
    """Dépendance FastAPI limitant les requêtes par adresse cliente."""

    nom_max = f"RATE_LIMIT_{portee.upper()}_MAX"
    nom_fenetre = f"RATE_LIMIT_{portee.upper()}_FENETRE"

    def dependance(request: Request) -> None:
        max_requetes = _entier_env(nom_max, max_defaut)
        fenetre = _entier_env(nom_fenetre, fenetre_defaut_secondes)
        if max_requetes <= 0 or fenetre <= 0:
            return
        cle = f"ip:{portee}:{_adresse_cliente(request)}"
        autorise, retry_after = _limiteur.autoriser(cle, max_requetes, fenetre)
        if not autorise:
            raise _refuser_limite(retry_after)

    return dependance


def verifier_limite_agent(
    portee: str,
    agent_id: str,
    max_defaut: int,
    fenetre_defaut_secondes: int = 60,
) -> None:
    """Limite les tentatives visant un même agent, toutes adresses confondues."""
    max_requetes = _entier_env(f"RATE_LIMIT_{portee.upper()}_MAX", max_defaut)
    fenetre = _entier_env(
        f"RATE_LIMIT_{portee.upper()}_FENETRE", fenetre_defaut_secondes
    )
    if max_requetes <= 0 or fenetre <= 0:
        return
    empreinte = hashlib.sha256(agent_id.encode("utf-8")).hexdigest()
    autorise, retry_after = _limiteur.autoriser(
        f"agent:{portee}:{empreinte}", max_requetes, fenetre
    )
    if not autorise:
        raise _refuser_limite(retry_after)
