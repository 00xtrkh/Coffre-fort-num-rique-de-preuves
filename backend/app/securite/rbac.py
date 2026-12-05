"""Contrôle d'accès basé sur les rôles (RBAC) à partir du JWT."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Header, HTTPException, status

from .jetons import ErreurJeton, decoder_jeton


def exiger_role(*roles: str) -> Callable[..., dict]:
    """Construit une dépendance FastAPI exigeant l'un des rôles fournis."""

    def dependance(
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Jeton manquant",
            )
        jeton = authorization.split(" ", 1)[1].strip()
        try:
            claims = decoder_jeton(jeton)
        except ErreurJeton as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Jeton invalide",
            ) from exc

        if roles and claims.get("role") not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Rôle insuffisant",
            )
        return claims

    return dependance
