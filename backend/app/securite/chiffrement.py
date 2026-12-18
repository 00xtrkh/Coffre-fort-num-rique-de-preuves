"""Chiffrement AES-256-GCM des gabarits biométriques, preuves et secrets F8.

Chaque usage possède sa propre clé maître (``BIOMETRIC_MASTER_KEY``,
``PROOF_MASTER_KEY``, ``ALTERNATIVE_MASTER_KEY``). Les nouveaux chiffrements
utilisent des données associées (AAD) qui lient le texte chiffré à son
propriétaire et à sa modalité ; un préfixe de version distingue ce format des
anciennes lignes chiffrées sans AAD, qui restent lisibles pour la migration.
"""

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class ErreurChiffrement(ValueError):
    pass


PREFIXE_GABARIT_AAD = b"GAB2"
PREFIXE_SECRET_AAD = b"SEC2"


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
    """Clé maître dédiée aux gabarits biométriques (jamais partagée)."""
    return _cle_base64("BIOMETRIC_MASTER_KEY")


def cle_alternative() -> bytes:
    """Clé maître dédiée aux secrets de la méthode alternative (F8)."""
    return _cle_base64("ALTERNATIVE_MASTER_KEY")


def _aad_gabarit(agent_id: str, modalite: str) -> bytes:
    return f"gabarit:v1:{agent_id}:{modalite}".encode("utf-8")


def _aad_secret(agent_id: str) -> bytes:
    return f"alternative:totp:v1:{agent_id}".encode("utf-8")


def chiffrer_gabarit(
    gabarit: bytes, agent_id: str, modalite: str
) -> tuple[bytes, bytes]:
    """Chiffre un gabarit lié à son agent et à sa modalité."""

    if not agent_id or not modalite:
        raise ErreurChiffrement("Contexte agent/modalité obligatoire pour un gabarit")
    iv = os.urandom(12)
    chiffre = AESGCM(cle_maitre_biometrique()).encrypt(
        iv, gabarit, _aad_gabarit(agent_id, modalite)
    )
    return PREFIXE_GABARIT_AAD + chiffre, iv


def dechiffrer_gabarit(
    gabarit_chiffre: bytes, iv: bytes, agent_id: str, modalite: str
) -> bytes:
    cle = cle_maitre_biometrique()
    try:
        if gabarit_chiffre.startswith(PREFIXE_GABARIT_AAD):
            return AESGCM(cle).decrypt(
                iv,
                gabarit_chiffre[len(PREFIXE_GABARIT_AAD):],
                _aad_gabarit(agent_id, modalite),
            )
        # Compatibilité avec les gabarits créés avant l'ajout de l'AAD.
        return AESGCM(cle).decrypt(iv, gabarit_chiffre, None)
    except (InvalidTag, ValueError) as exc:
        raise ErreurChiffrement("Gabarit biométrique illisible") from exc


def chiffrer_secret(secret: bytes, agent_id: str) -> tuple[bytes, bytes]:
    """Chiffre un secret F8 avec la clé alternative et l'identifiant de l'agent."""

    if not agent_id:
        raise ErreurChiffrement("Identifiant agent obligatoire pour un secret F8")
    iv = os.urandom(12)
    chiffre = AESGCM(cle_alternative()).encrypt(iv, secret, _aad_secret(agent_id))
    return PREFIXE_SECRET_AAD + chiffre, iv


def dechiffrer_secret(secret_chiffre: bytes, iv: bytes, agent_id: str) -> bytes:
    try:
        if secret_chiffre.startswith(PREFIXE_SECRET_AAD):
            return AESGCM(cle_alternative()).decrypt(
                iv,
                secret_chiffre[len(PREFIXE_SECRET_AAD):],
                _aad_secret(agent_id),
            )
        # Anciens secrets TOTP chiffrés avec BIOMETRIC_MASTER_KEY sans AAD.
        return AESGCM(cle_maitre_biometrique()).decrypt(iv, secret_chiffre, None)
    except (InvalidTag, ValueError, ErreurChiffrement) as exc:
        raise ErreurChiffrement("Secret alternatif illisible") from exc
