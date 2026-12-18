"""Tests P1 : séparation des clés et liaison AAD des gabarits, secrets et preuves."""

import base64
import hashlib
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.securite.chiffrement import (
    ErreurChiffrement,
    chiffrer_gabarit,
    chiffrer_secret,
    dechiffrer_gabarit,
    dechiffrer_secret,
)
from app.stockage.fichiers import (
    FichierPreuveError,
    chiffrer_fichier,
    dechiffrer_et_verifier,
    master_key,
)


def test_gabarit_lie_a_l_agent_et_a_la_modalite() -> None:
    chiffre, iv = chiffrer_gabarit(b"gabarit-visage", "agent-a", "VISAGE")

    assert dechiffrer_gabarit(chiffre, iv, "agent-a", "VISAGE") == b"gabarit-visage"
    with pytest.raises(ErreurChiffrement):
        dechiffrer_gabarit(chiffre, iv, "agent-b", "VISAGE")
    with pytest.raises(ErreurChiffrement):
        dechiffrer_gabarit(chiffre, iv, "agent-a", "EMPREINTE")
    with pytest.raises(ErreurChiffrement):
        dechiffrer_gabarit(chiffre[:-1] + bytes([chiffre[-1] ^ 1]), iv, "agent-a", "VISAGE")


def test_gabarit_legacy_sans_aad_reste_lisible() -> None:
    cle = base64.urlsafe_b64decode(os.environ["BIOMETRIC_MASTER_KEY"].encode())
    iv = os.urandom(12)
    ancien = AESGCM(cle).encrypt(iv, b"gabarit-historique", None)

    assert (
        dechiffrer_gabarit(ancien, iv, "agent-historique", "VISAGE")
        == b"gabarit-historique"
    )


def test_secret_f8_lie_a_l_agent_et_utilise_une_cle_dediee() -> None:
    chiffre, iv = chiffrer_secret(b"SECRET-TOTP", "agent-a")

    assert dechiffrer_secret(chiffre, iv, "agent-a") == b"SECRET-TOTP"
    with pytest.raises(ErreurChiffrement):
        dechiffrer_secret(chiffre, iv, "agent-b")

    # Une clé alternative différente ne doit pas permettre le déchiffrement.
    ancienne = os.environ["ALTERNATIVE_MASTER_KEY"]
    os.environ["ALTERNATIVE_MASTER_KEY"] = base64.urlsafe_b64encode(
        os.urandom(32)
    ).decode()
    try:
        with pytest.raises(ErreurChiffrement):
            dechiffrer_secret(chiffre, iv, "agent-a")
    finally:
        os.environ["ALTERNATIVE_MASTER_KEY"] = ancienne


def test_secret_f8_legacy_sous_cle_biometrique_reste_lisible() -> None:
    cle = base64.urlsafe_b64decode(os.environ["BIOMETRIC_MASTER_KEY"].encode())
    iv = os.urandom(12)
    ancien = AESGCM(cle).encrypt(iv, b"ANCIEN-SECRET-TOTP", None)

    assert dechiffrer_secret(ancien, iv, "agent-historique") == b"ANCIEN-SECRET-TOTP"


def test_preuve_liee_a_son_identifiant_par_aad(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PROOF_STORAGE_DIR", str(tmp_path))
    contenu = b"preuve confidentielle"
    chemin, digest, cle_enveloppee, iv_fichier, iv_cle = chiffrer_fichier(
        contenu, "preuve-a"
    )

    assert (
        dechiffrer_et_verifier(
            chemin, cle_enveloppee, iv_fichier, iv_cle, digest, "preuve-a"
        )
        == contenu
    )
    with pytest.raises(FichierPreuveError, match="ALERTE_INTEGRITE"):
        dechiffrer_et_verifier(
            chemin, cle_enveloppee, iv_fichier, iv_cle, digest, "preuve-b"
        )

    # Déplacer le fichier ou la clé enveloppée d'une autre preuve est rejeté.
    autre_chemin, autre_digest, autre_cle, autre_iv, autre_iv_cle = chiffrer_fichier(
        contenu, "preuve-b"
    )
    with pytest.raises(FichierPreuveError, match="ALERTE_INTEGRITE"):
        dechiffrer_et_verifier(
            autre_chemin, cle_enveloppee, iv_fichier, iv_cle, digest, "preuve-a"
        )
    with pytest.raises(FichierPreuveError, match="ALERTE_INTEGRITE"):
        dechiffrer_et_verifier(
            chemin, autre_cle, iv_fichier, iv_cle, digest, "preuve-a"
        )


def test_preuve_legacy_sans_aad_reste_lisible(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PROOF_STORAGE_DIR", str(tmp_path))
    contenu = b"preuve historique"
    digest = hashlib.sha256(contenu).hexdigest()
    cle_fichier = AESGCM.generate_key(bit_length=256)
    iv_fichier = os.urandom(12)
    donnees = AESGCM(cle_fichier).encrypt(iv_fichier, contenu, None)
    iv_cle = os.urandom(12)
    cle_enveloppee = AESGCM(master_key()).encrypt(iv_cle, cle_fichier, None)
    chemin = Path(tmp_path) / "preuve-historique.bin"
    chemin.write_bytes(donnees)

    assert (
        dechiffrer_et_verifier(
            str(chemin),
            cle_enveloppee,
            iv_fichier,
            iv_cle,
            digest,
            "preuve-historique",
        )
        == contenu
    )
