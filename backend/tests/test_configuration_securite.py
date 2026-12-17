"""Tests P1 : validation de la configuration de sécurité au démarrage."""

import base64
import os

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.securite import configuration
from app.securite.jetons import valider_secret_jeton
from app.stockage.ancrage import (
    valider_cles_publiques_ancrage,
    valider_configuration_ancrage,
)
from app.stockage.journal_db import charger_cles_publiques_journal


def _publique(graine_base64: str) -> str:
    cle = Ed25519PrivateKey.from_private_bytes(
        base64.urlsafe_b64decode(graine_base64.encode())
    )
    publique = cle.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return base64.urlsafe_b64encode(publique).decode()


def test_trois_cles_aes_distinctes_obligatoires(monkeypatch) -> None:
    cle = base64.urlsafe_b64encode(b"a" * 32).decode()
    monkeypatch.setenv("PROOF_MASTER_KEY", cle)
    monkeypatch.setenv("BIOMETRIC_MASTER_KEY", cle)
    monkeypatch.setenv("ALTERNATIVE_MASTER_KEY", base64.urlsafe_b64encode(b"b" * 32).decode())
    with pytest.raises(ValueError, match="trois clés distinctes"):
        configuration.valider_cles_chiffrement()

    monkeypatch.delenv("ALTERNATIVE_MASTER_KEY")
    with pytest.raises(ValueError, match="ALTERNATIVE_MASTER_KEY"):
        configuration.valider_cles_chiffrement()


def test_secret_jwt_court_refuse(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "x" * 31)
    with pytest.raises(ValueError, match="JWT_SECRET"):
        valider_secret_jeton()
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    valider_secret_jeton()


@pytest.mark.parametrize(
    ("variable", "valeur"),
    [
        ("AUTH_SEUIL", "1.2"),
        ("AUTH_SEUIL", "-0.1"),
        ("AUTH_MIN_VISAGE", "1.5"),
        ("AUTH_MIN_EMPREINTE", "-1"),
        ("AUTH_MAX_ECHECS", "0"),
        ("AUTH_DUREE_VERROU", "0"),
        ("AUTH_DUREE_JETON", "0"),
        ("AUTH_POIDS_VISAGE", "x"),
    ],
)
def test_parametres_authentification_invalides_refuses(
    monkeypatch, variable: str, valeur: str
) -> None:
    monkeypatch.setenv(variable, valeur)
    with pytest.raises(ValueError, match="Configuration d'authentification invalide"):
        configuration.valider_parametres_authentification()


def test_backend_valide_sans_cle_privee_d_ancrage(monkeypatch) -> None:
    """Le backend n'a besoin que des clés publiques pour vérifier les ancrages."""
    publique_ancrage = _publique(os.environ["JOURNAL_ANCHOR_SIGNING_KEY"])
    monkeypatch.delenv("JOURNAL_ANCHOR_SIGNING_KEY")
    monkeypatch.setenv("JOURNAL_ANCHOR_VERIFYING_KEY", publique_ancrage)

    cles = valider_cles_publiques_ancrage()
    assert cles["anchor-test-ephemeral"] == base64.urlsafe_b64decode(publique_ancrage)
    configuration.valider_cles_journal_et_ancrage()
    configuration.valider_configuration()


def test_worker_valide_sans_cle_privee_du_journal(monkeypatch) -> None:
    """Le worker ne reçoit que la clé publique du journal et sa clé d'ancrage."""
    publique_journal = _publique(os.environ["JOURNAL_SIGNING_KEY"])
    monkeypatch.delenv("JOURNAL_SIGNING_KEY")
    monkeypatch.setenv("JOURNAL_VERIFYING_KEY", publique_journal)

    cles = charger_cles_publiques_journal()
    assert cles["test-ephemeral"] == base64.urlsafe_b64decode(publique_journal)
    valider_configuration_ancrage()
    configuration.valider_cles_journal_et_ancrage()


def test_worker_refuse_la_meme_cle_pour_journal_et_ancrage(monkeypatch) -> None:
    monkeypatch.setenv(
        "JOURNAL_ANCHOR_SIGNING_KEY",
        os.environ["JOURNAL_SIGNING_KEY"],
    )
    with pytest.raises(ValueError, match="distinctes"):
        configuration.valider_cles_journal_et_ancrage()


def test_worker_refuse_cle_publique_journal_absente(monkeypatch) -> None:
    for variable in (
        "JOURNAL_SIGNING_KEY",
        "JOURNAL_VERIFYING_KEY",
        "JOURNAL_VERIFYING_KEYS",
    ):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValueError, match="JOURNAL_VERIFYING_KEY"):
        configuration.valider_cles_journal_et_ancrage()


def test_backend_refuse_cle_publique_ancrage_absente(monkeypatch) -> None:
    for variable in (
        "JOURNAL_ANCHOR_SIGNING_KEY",
        "JOURNAL_ANCHOR_VERIFYING_KEY",
        "JOURNAL_ANCHOR_VERIFYING_KEYS",
    ):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValueError, match="JOURNAL_ANCHOR_VERIFYING_KEY"):
        valider_cles_publiques_ancrage()


def test_configuration_complete_valide_avec_les_valeurs_de_test() -> None:
    configuration.valider_configuration()


def test_demarrage_refuse_une_configuration_invalide(monkeypatch) -> None:
    from app import main

    def configuration_invalide() -> None:
        raise ValueError("configuration refusée")

    monkeypatch.setattr(main, "valider_configuration", configuration_invalide)
    with pytest.raises(ValueError, match="configuration refusée"):
        main.startup()


def test_cles_journal_et_ancrage_identiques_refusees_au_demarrage(
    monkeypatch,
) -> None:
    monkeypatch.setenv(
        "JOURNAL_ANCHOR_SIGNING_KEY", os.environ["JOURNAL_SIGNING_KEY"]
    )
    with pytest.raises(ValueError, match="distinctes"):
        configuration.valider_configuration()
