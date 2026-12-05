"""Chiffrement et lecture des fichiers de preuve (tâches F3 et F4 d'Aya)."""

import base64
import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class FichierPreuveError(ValueError):
    pass


def storage_dir() -> Path:
    path = Path(os.getenv("PROOF_STORAGE_DIR", "storage"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def master_key() -> bytes:
    """Récupère la clé maître; elle ne doit pas être écrite dans la base."""

    encoded = os.getenv("PROOF_MASTER_KEY")
    if not encoded:
        raise FichierPreuveError(
            "PROOF_MASTER_KEY est obligatoire pour chiffrer une preuve"
        )
    try:
        key = base64.urlsafe_b64decode(encoded.encode())
    except Exception as exc:
        raise FichierPreuveError("PROOF_MASTER_KEY n'est pas en base64 valide") from exc
    if len(key) != 32:
        raise FichierPreuveError("PROOF_MASTER_KEY doit contenir 32 octets")
    return key


def chiffrer_fichier(contenu: bytes, preuve_id: str) -> tuple[str, str, bytes, bytes, bytes]:
    """Chiffre le fichier et retourne chemin, hash, clé enveloppée et deux IV."""

    # F3 demande AES-256-GCM et SHA-256 pendant le dépôt.
    digest = hashlib.sha256(contenu).hexdigest()
    cle_fichier = AESGCM.generate_key(bit_length=256)
    iv_fichier = os.urandom(12)
    contenu_chiffre = AESGCM(cle_fichier).encrypt(iv_fichier, contenu, None)
    cle_maitre = master_key()
    iv_cle = os.urandom(12)
    cle_enveloppee = AESGCM(cle_maitre).encrypt(iv_cle, cle_fichier, None)
    destination = storage_dir() / f"{preuve_id}.bin"
    destination.write_bytes(contenu_chiffre)
    return str(destination), digest, cle_enveloppee, iv_fichier, iv_cle


def dechiffrer_et_verifier(
    chemin: str, cle_enveloppee: bytes, iv_fichier: bytes, iv_cle: bytes, hash_attendu: str
) -> bytes:
    """Déchiffre puis vérifie l'intégrité avant toute consultation F4."""

    try:
        cle_fichier = AESGCM(master_key()).decrypt(iv_cle, cle_enveloppee, None)
        contenu = AESGCM(cle_fichier).decrypt(
            iv_fichier, Path(chemin).read_bytes(), None
        )
    except (InvalidTag, OSError) as exc:
        # F4 : une altération doit devenir une alerte métier, pas une erreur technique.
        raise FichierPreuveError("ALERTE_INTEGRITE") from exc
    hash_obtenu = hashlib.sha256(contenu).hexdigest()
    if hash_obtenu != hash_attendu:
        raise FichierPreuveError("ALERTE_INTEGRITE")
    return contenu
