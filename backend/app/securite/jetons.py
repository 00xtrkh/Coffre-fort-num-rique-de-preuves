"""Émission et vérification des JWT courts (F2)."""

import os
from datetime import UTC, datetime, timedelta

import jwt
from jwt import InvalidTokenError


class ErreurJeton(ValueError):
    pass


def duree_jeton_secondes() -> int:
    return int(os.getenv("AUTH_DUREE_JETON", "300"))


def _secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise ErreurJeton("JWT_SECRET n'est pas configuré")
    return secret


def creer_jeton(agent) -> str:
    maintenant = datetime.now(UTC)
    payload = {
        "sub": agent.id,
        "pseudonyme": agent.pseudonyme,
        "role": agent.role.nom,
        "iat": maintenant,
        "exp": maintenant + timedelta(seconds=duree_jeton_secondes()),
    }
    return jwt.encode(payload, _secret(), algorithm="HS256")


def decoder_jeton(jeton: str) -> dict:
    try:
        return jwt.decode(jeton, _secret(), algorithms=["HS256"])
    except (InvalidTokenError, ValueError) as exc:
        raise ErreurJeton("Jeton invalide ou expiré") from exc
