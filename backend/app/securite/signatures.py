"""Vérification des signatures Ed25519 et signature du journal d'audit."""

import base64
import hashlib
import os
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_FORMAT_BASE64URL = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")
_FORMAT_IDENTIFIANT_CLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def identifiant_cle_signature_journal() -> str:
    """Retourne l'identifiant stable associé à la clé active de signature."""
    identifiant = os.getenv("JOURNAL_SIGNING_KEY_ID", "default")
    if not _FORMAT_IDENTIFIANT_CLE.fullmatch(identifiant):
        raise ValueError(
            "JOURNAL_SIGNING_KEY_ID doit être un identifiant simple de 1 à 64 caractères."
        )
    return identifiant


def message_a_signer(nonce: bytes, visage: bytes, empreinte: bytes) -> bytes:
    """Lie le nonce aux deux captures pour empêcher leur substitution."""

    return b"|".join(
        (
            nonce,
            hashlib.sha256(visage).digest(),
            hashlib.sha256(empreinte).digest(),
        )
    )


def verifier_signature(cle_publique: bytes, message: bytes, signature: bytes) -> bool:
    """Vérifie que ``signature`` est la signature Ed25519 de ``message``."""

    try:
        Ed25519PublicKey.from_public_bytes(cle_publique).verify(signature, message)
    except (InvalidSignature, TypeError, ValueError):
        return False
    return True


def cle_signature_journal() -> Ed25519PrivateKey | None:
    """Clé de signature du journal, hors base; absente en développement."""

    encoded = os.getenv("JOURNAL_SIGNING_KEY")
    if not encoded:
        return None
    if not _FORMAT_BASE64URL.fullmatch(encoded):
        raise ValueError("JOURNAL_SIGNING_KEY doit être en base64 URL-safe.")
    try:
        graine = base64.b64decode(encoded.encode(), altchars=b"-_", validate=True)
    except Exception as exc:
        raise ValueError("JOURNAL_SIGNING_KEY n'est pas en base64 valide") from exc
    if len(graine) != 32:
        raise ValueError("JOURNAL_SIGNING_KEY doit contenir 32 octets")
    return Ed25519PrivateKey.from_private_bytes(graine)


def signer_journal(message: bytes) -> bytes:
    cle = cle_signature_journal()
    if cle is None:
        raise ValueError("JOURNAL_SIGNING_KEY doit être configurée pour écrire dans le journal.")
    return cle.sign(message)


def valider_configuration_signature_journal() -> None:
    """Échoue au démarrage si la signature obligatoire n'est pas configurée."""
    if cle_signature_journal() is None:
        raise ValueError("JOURNAL_SIGNING_KEY doit être configurée en mode sécurisé.")
    identifiant_cle_signature_journal()


def verifier_signature_journal(
    cle_publique: bytes, message: bytes, signature: bytes
) -> bool:
    """Vérifie une signature du journal et refuse explicitement une signature vide."""
    if not signature:
        return False
    return verifier_signature(cle_publique, message, signature)
