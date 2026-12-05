"""Vérification des signatures Ed25519 et signature du journal d'audit."""

import base64
import hashlib
import os

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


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
    except (InvalidSignature, ValueError):
        return False
    return True


def cle_signature_journal() -> Ed25519PrivateKey | None:
    """Clé de signature du journal, hors base; absente en développement."""

    encoded = os.getenv("JOURNAL_SIGNING_KEY")
    if not encoded:
        return None
    try:
        graine = base64.urlsafe_b64decode(encoded.encode())
    except Exception as exc:
        raise ValueError("JOURNAL_SIGNING_KEY n'est pas en base64 valide") from exc
    if len(graine) != 32:
        raise ValueError("JOURNAL_SIGNING_KEY doit contenir 32 octets")
    return Ed25519PrivateKey.from_private_bytes(graine)


def signer_journal(message: bytes) -> bytes:
    cle = cle_signature_journal()
    if cle is None:
        return b""
    return cle.sign(message)
