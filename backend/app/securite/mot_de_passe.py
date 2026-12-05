"""Hachage Argon2id des mots de passe de la méthode alternative (F8)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()


def hacher(mot_de_passe: str) -> str:
    return _hasher.hash(mot_de_passe)


def verifier(hash_argon2: str, mot_de_passe: str) -> bool:
    try:
        return _hasher.verify(hash_argon2, mot_de_passe)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
