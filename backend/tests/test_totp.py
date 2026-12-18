"""Tests P1 : codes TOTP bornés dans le temps et identifiants de pas uniques."""

from datetime import UTC, datetime, timedelta

import pyotp

from app.securite.totp import pas_valide, verifier_code


def test_pas_valide_accepte_la_fenetre_et_retourne_le_pas() -> None:
    secret = pyotp.random_base32()
    maintenant = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    pas_courant = int(maintenant.timestamp()) // 30

    for decalage in (-1, 0, 1):
        instant = maintenant + timedelta(seconds=30 * decalage)
        code = pyotp.TOTP(secret).at(instant)
        assert pas_valide(secret, code, maintenant) == pas_courant + decalage

    hors_fenetre = pyotp.TOTP(secret).at(maintenant + timedelta(seconds=90))
    assert pas_valide(secret, hors_fenetre, maintenant) is None
    assert pas_valide(secret, "abcdef", maintenant) is None
    assert pas_valide(secret, "12345", maintenant) is None
    assert pas_valide(secret, "1234567", maintenant) is None
    assert pas_valide(secret, "", maintenant) is None


def test_verifier_code_utilise_l_horloge_courante() -> None:
    secret = pyotp.random_base32()
    assert verifier_code(secret, pyotp.TOTP(secret).now()) is True
    assert verifier_code(secret, "00000x") is False
