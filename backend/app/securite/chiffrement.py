"""Chiffrement AES-256-GCM des gabarits biométriques (F1/F2)."""

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class ErreurChiffrement(ValueError):
    pass


def _cle_base64(nom: str) -> bytes:
    encoded = os.getenv(nom)
    if not encoded:
        raise ErreurChiffrement(f"{nom} est obligatoire pour chiffrer un gabarit")
    try:
        cle = base64.urlsafe_b64decode(encoded.encode())
    except Exception as exc:
        raise ErreurChiffrement(f"{nom} n'est pas en base64 valide") from exc
    if len(cle) != 32:
        raise ErreurChiffrement(f"{nom} doit contenir 32 octets")
    return cle


def cle_maitre_biometrique() -> bytes:
    """Clé maître hors base, partagée avec les preuves si non redéfinie."""

    nom = (
        "BIOMETRIC_MASTER_KEY"
        if os.getenv("BIOMETRIC_MASTER_KEY")
        else "PROOF_MASTER_KEY"
    )
    return _cle_base64(nom)


def chiffrer_gabarit(gabarit: bytes) -> tuple[bytes, bytes]:
    """Chiffre un gabarit et retourne le texte chiffré et son IV unique."""

    iv = os.urandom(12)
    return AESGCM(cle_maitre_biometrique()).encrypt(iv, gabarit, None), iv


def dechiffrer_gabarit(gabarit_chiffre: bytes, iv: bytes) -> bytes:
    try:
        return AESGCM(cle_maitre_biometrique()).decrypt(iv, gabarit_chiffre, None)
    except (InvalidTag, ValueError) as exc:
        raise ErreurChiffrement("Gabarit biométrique illisible") from exc


def chiffrer_secret(secret: bytes) -> tuple[bytes, bytes]:
    """Chiffre un secret (ex. graine TOTP) avec la même clé maître."""

    return chiffrer_gabarit(secret)


def dechiffrer_secret(secret_chiffre: bytes, iv: bytes) -> bytes:
    try:
        return dechiffrer_gabarit(secret_chiffre, iv)
    except ErreurChiffrement as exc:
        raise ErreurChiffrement("Secret alternatif illisible") from exc
