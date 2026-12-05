"""Codes TOTP de la méthode alternative (F8)."""

import pyotp

ISSUER = "Coffre-fort ENSET"


def generer_secret() -> str:
    return pyotp.random_base32()


def verifier_code(secret: str, code: str) -> bool:
    if not code or not code.isdigit():
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def code_actuel(secret: str) -> str:
    return pyotp.TOTP(secret).now()


def uri_provisionnement(secret: str, nom: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=nom, issuer_name=ISSUER)
