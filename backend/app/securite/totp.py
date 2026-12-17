"""Codes TOTP de la méthode alternative (F8)."""

import hmac
from datetime import UTC, datetime

import pyotp

ISSUER = "Coffre-fort ENSET"
INTERVALLE_SECONDES = 30
FENETRE_TOLEREE = 1


def generer_secret() -> str:
    return pyotp.random_base32()


def pas_valide(
    secret: str, code: str, instant: datetime | None = None
) -> int | None:
    """Retourne le pas de 30 s du code valide, ou ``None`` sinon.

    La fenêtre tolérée reste de ±1 pas pour absorber une dérive d'horloge.
    Le numéro de pas retourné permet à l'appelant d'interdire le rejeu d'un
    même code, y compris avec un nouveau défi.
    """
    if not code or not code.isdigit() or len(code) != 6:
        return None
    instant = instant or datetime.now(UTC)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    pas_courant = int(instant.timestamp()) // INTERVALLE_SECONDES
    totp = pyotp.TOTP(secret, interval=INTERVALLE_SECONDES)
    for pas in range(
        pas_courant - FENETRE_TOLEREE, pas_courant + FENETRE_TOLEREE + 1
    ):
        if hmac.compare_digest(totp.generate_otp(pas), code):
            return pas
    return None


def verifier_code(secret: str, code: str) -> bool:
    return pas_valide(secret, code) is not None


def code_actuel(secret: str) -> str:
    return pyotp.TOTP(secret).now()


def uri_provisionnement(secret: str, nom: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=nom, issuer_name=ISSUER)
