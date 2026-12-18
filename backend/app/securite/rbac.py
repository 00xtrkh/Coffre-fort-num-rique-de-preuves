"""Contrôle d'accès basé sur les rôles (RBAC) à partir du JWT."""

from collections.abc import Callable
from datetime import date
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from ..stockage.database import Agent, get_db
from .jetons import ErreurJeton, decoder_jeton


def session_toujours_valide(db: Session, claims: dict) -> bool:
    """F7 : un jeton n'est accepté que si l'agent est encore ACTIF en base.

    Après une suspension ou une révocation, les jetons déjà émis sont donc
    refusés immédiatement, sans attendre leur expiration.
    """
    agent = db.get(Agent, claims.get("sub"))
    if agent is None or agent.statut != "ACTIF":
        return False
    if agent.role is None or agent.role.nom != claims.get("role"):
        return False
    if agent.date_fin_habilitation is not None and agent.date_fin_habilitation < date.today():
        return False
    return True


def exiger_role(
    *roles: str, portees: tuple[str, ...] | None = None
) -> Callable[..., dict]:
    """Construit une dépendance FastAPI exigeant un rôle et/ou une portée."""

    def dependance(
        db: Annotated[Session, Depends(get_db)],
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
        if portees is not None and claims.get("portee") not in portees:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Portée insuffisante",
            )
        if not session_toujours_valide(db, claims):
            # Même code que F5 (agent_autorise) pour un agent qui n'est plus actif.
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent inactif ou session révoquée",
            )
        return claims

    return dependance
