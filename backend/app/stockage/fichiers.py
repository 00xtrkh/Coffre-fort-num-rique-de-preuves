"""Chiffrement et lecture des fichiers de preuve (tâches F3 et F4 d'Aya)."""

import base64
import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class FichierPreuveError(ValueError):
    pass


# Préfixe de version des nouveaux chiffrements liés à l'identifiant de preuve
# par des données associées (AAD). Les anciennes lignes sans préfixe restent
# lisibles sans AAD pour permettre la migration des bases existantes.
PREFIXE_PREUVE_AAD = b"PRV2"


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


def _aad_cle(preuve_id: str) -> bytes:
    return f"preuve:cle:v1:{preuve_id}".encode("utf-8")


def _aad_fichier(preuve_id: str) -> bytes:
    return f"preuve:fichier:v1:{preuve_id}".encode("utf-8")


def chiffrer_fichier(contenu: bytes, preuve_id: str) -> tuple[str, str, bytes, bytes, bytes]:
    """Chiffre le fichier et retourne chemin, hash, clé enveloppée et deux IV.

    La clé de fichier enveloppée et le contenu chiffré sont liés à ``preuve_id``
    par AAD : un fichier ou une clé déplacé vers une autre preuve est rejeté.
    """

    if not preuve_id:
        raise FichierPreuveError("Identifiant de preuve obligatoire")
    # F3 demande AES-256-GCM et SHA-256 pendant le dépôt.
    digest = hashlib.sha256(contenu).hexdigest()
    cle_fichier = AESGCM.generate_key(bit_length=256)
    iv_fichier = os.urandom(12)
    contenu_chiffre = PREFIXE_PREUVE_AAD + AESGCM(cle_fichier).encrypt(
        iv_fichier, contenu, _aad_fichier(preuve_id)
    )
    cle_maitre = master_key()
    iv_cle = os.urandom(12)
    cle_enveloppee = PREFIXE_PREUVE_AAD + AESGCM(cle_maitre).encrypt(
        iv_cle, cle_fichier, _aad_cle(preuve_id)
    )
    destination = storage_dir() / f"{preuve_id}.bin"
    destination.write_bytes(contenu_chiffre)
    return str(destination), digest, cle_enveloppee, iv_fichier, iv_cle


def dechiffrer_et_verifier(
    chemin: str,
    cle_enveloppee: bytes,
    iv_fichier: bytes,
    iv_cle: bytes,
    hash_attendu: str,
    preuve_id: str,
) -> bytes:
    """Déchiffre puis vérifie l'intégrité avant toute consultation F4."""

    try:
        donnees_fichier = Path(chemin).read_bytes()
        if cle_enveloppee.startswith(PREFIXE_PREUVE_AAD):
            if not donnees_fichier.startswith(PREFIXE_PREUVE_AAD):
                raise FichierPreuveError("ALERTE_INTEGRITE")
            cle_fichier = AESGCM(master_key()).decrypt(
                iv_cle,
                cle_enveloppee[len(PREFIXE_PREUVE_AAD):],
                _aad_cle(preuve_id),
            )
            contenu = AESGCM(cle_fichier).decrypt(
                iv_fichier,
                donnees_fichier[len(PREFIXE_PREUVE_AAD):],
                _aad_fichier(preuve_id),
            )
        else:
            # Compatibilité avec les preuves déposées avant l'ajout de l'AAD.
            cle_fichier = AESGCM(master_key()).decrypt(iv_cle, cle_enveloppee, None)
            contenu = AESGCM(cle_fichier).decrypt(iv_fichier, donnees_fichier, None)
    except (InvalidTag, OSError) as exc:
        # F4 : une altération doit devenir une alerte métier, pas une erreur technique.
        raise FichierPreuveError("ALERTE_INTEGRITE") from exc
    hash_obtenu = hashlib.sha256(contenu).hexdigest()
    if hash_obtenu != hash_attendu:
        raise FichierPreuveError("ALERTE_INTEGRITE")
    return contenu
