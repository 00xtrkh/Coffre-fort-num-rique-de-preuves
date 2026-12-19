"""Contrôle d'accès basé sur les rôles (RBAC) à partir du JWT."""

import os
from collections.abc import Callable
from datetime import date
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..stockage.database import Agent, get_db
from .jetons import ErreurJeton, decoder_jeton
from .sessions import COOKIE_NAME, cookie_mode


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
        request: Request,
        db: Annotated[Session, Depends(get_db)],
        authorization: Annotated[str | None, Header()] = None,
        session_cookie: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None,
    ) -> dict:
        allow_bearer = os.getenv("AUTH_ALLOW_BEARER", "true").strip().lower() in {"1", "true", "yes", "on"}
        bearer = None
        if authorization and authorization.lower().startswith("bearer ") and allow_bearer:
            bearer = authorization.split(" ", 1)[1].strip()
        jeton = session_cookie if cookie_mode() else None
        if bearer:
            jeton = bearer
        if not jeton:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session manquante",
            )
        if session_cookie and cookie_mode() and request.method.upper() not in {"GET", "HEAD", "OPTIONS"} and not bearer:
            origin = request.headers.get("origin")
            public_origin = os.getenv("PUBLIC_BASE_URL", "http://localhost:5173").rstrip("/")
            if not origin or origin.rstrip("/") != public_origin:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origine de requête refusée")
        try:
            claims = decoder_jeton(jeton)
        except ErreurJeton as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session invalide ou expirée",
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
