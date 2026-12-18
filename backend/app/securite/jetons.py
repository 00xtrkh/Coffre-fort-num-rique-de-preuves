"""Émission et vérification des JWT courts (F2)."""

import os
from datetime import UTC, datetime, timedelta

import jwt
from jwt import InvalidTokenError


class ErreurJeton(ValueError):
    pass


PORTEE_COMPLETE = "COMPLETE"
PORTEE_CONSULTATION = "CONSULTATION"


def duree_jeton_secondes() -> int:
    return int(os.getenv("AUTH_DUREE_JETON", "300"))


def _secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise ErreurJeton("JWT_SECRET n'est pas configuré")
    return secret


def valider_secret_jeton() -> None:
    """Refuse au démarrage un secret HMAC absent ou trop court."""
    secret = os.getenv("JWT_SECRET")
    if not secret or len(secret) < 32:
        raise ValueError(
            "JWT_SECRET doit être défini et contenir au moins 32 caractères"
        )


def creer_jeton(
    agent,
    *,
    portee: str = PORTEE_COMPLETE,
    duree_secondes: int | None = None,
    claims_supplementaires: dict | None = None,
) -> str:
    maintenant = datetime.now(UTC)
    payload = {
        "sub": agent.id,
        "pseudonyme": agent.pseudonyme,
        "role": agent.role.nom,
        "portee": portee,
        "iat": maintenant,
        "exp": maintenant
        + timedelta(
            seconds=duree_secondes
            if duree_secondes is not None
            else duree_jeton_secondes()
        ),
    }
    if claims_supplementaires:
        payload.update(claims_supplementaires)
    return jwt.encode(payload, _secret(), algorithm="HS256")


def decoder_jeton(jeton: str) -> dict:
    try:
        return jwt.decode(jeton, _secret(), algorithms=["HS256"])
    except (InvalidTokenError, ValueError) as exc:
        raise ErreurJeton("Jeton invalide ou expiré") from exc
