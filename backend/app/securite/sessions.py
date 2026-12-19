"""Helpers for same-origin HttpOnly browser sessions."""

import os
from datetime import datetime, timezone

from fastapi import Response

COOKIE_NAME = "coffre_session"


def cookie_mode() -> bool:
    return os.getenv("AUTH_COOKIE_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}


def cookie_secure() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() == "production"


def set_session_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=cookie_secure(),
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        httponly=True,
        secure=cookie_secure(),
        samesite="strict",
        path="/",
    )


def session_expiration(claims: dict) -> datetime:
    valeur = claims.get("exp")
    if not isinstance(valeur, (int, float)):
        raise ValueError("Jeton sans échéance")
    return datetime.fromtimestamp(valeur, tz=timezone.utc)
