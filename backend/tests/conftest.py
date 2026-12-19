"""Configuration isolée des tests F3/F4."""

import base64
import os
import tempfile

import pytest


def pytest_configure() -> None:
    # A repository-local .env may contain real secrets; tests always use their
    # own ephemeral values and never load that file.
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["APP_ENV"] = "development"
    os.environ["AUTH_COOKIE_MODE"] = "false"
    os.environ["AUTH_ALLOW_BEARER"] = "true"
    os.environ["PUBLIC_BASE_URL"] = "http://localhost:5173"
    os.environ["MULTIPART_SPOOL_MAX_BYTES"] = str(32 * 1024 * 1024)
    # Ces tests couvrent F2/F7 sans classifier les captures de démonstration PAD.
    # La configuration d'exécution (.env.example) garde P3 activé par défaut.
    os.environ["FACE_LIVENESS_ENABLED"] = "false"
    # Les tests Aya ne doivent pas utiliser la base ou le stockage de production.
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["PROOF_MASTER_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
    os.environ["PROOF_STORAGE_DIR"] = tempfile.mkdtemp(prefix="preuves-tests-")
    os.environ["JOURNAL_ANCHOR_FILE"] = os.path.join(
        tempfile.mkdtemp(prefix="ancrages-tests-"), "journal.jsonl"
    )
    # Configuration F2 : gabarits, JWT et signature du journal.
    os.environ["ALTERNATIVE_MASTER_KEY"] = base64.urlsafe_b64encode(
        os.urandom(32)
    ).decode()
    os.environ["BIOMETRIC_MASTER_KEY"] = base64.urlsafe_b64encode(
        os.urandom(32)
    ).decode()
    os.environ["JWT_SECRET"] = os.urandom(32).hex()
    os.environ["JOURNAL_SIGNING_KEY"] = base64.urlsafe_b64encode(
        os.urandom(32)
    ).decode()
    os.environ["JOURNAL_SIGNING_KEY_ID"] = "test-ephemeral"
    os.environ["JOURNAL_ANCHOR_SIGNING_KEY"] = base64.urlsafe_b64encode(
        os.urandom(32)
    ).decode()
    os.environ["JOURNAL_ANCHOR_SIGNING_KEY_ID"] = "anchor-test-ephemeral"
    # Les tests sont isolés des clés publiques éventuellement présentes dans
    # l'environnement utilisateur ou dans un gestionnaire de secrets local.
    for variable in (
        "JOURNAL_VERIFYING_KEY",
        "JOURNAL_VERIFYING_KEYS",
        "JOURNAL_LEGACY_VERIFYING_KEY",
        "JOURNAL_ANCHOR_VERIFYING_KEY",
        "JOURNAL_ANCHOR_VERIFYING_KEYS",
    ):
        os.environ.pop(variable, None)

    # L'empreinte est comparée par SourceAFIS (Java) : sans Java ou sans les .jar,
    # on arrête tout de suite avec un message clair (voir docs/sourceafis.md).
    from app.biometrie import empreinte

    if not empreinte.disponible():
        raise RuntimeError(
            "SourceAFIS indisponible : installer Java 17+ puis lancer "
            "« python scripts/installer_sourceafis.py » depuis backend/"
        )


@pytest.fixture(autouse=True)
def _reinitialiser_limiteur():
    from app.securite.limitation import reinitialiser_limiteur

    reinitialiser_limiteur()
    yield
    reinitialiser_limiteur()
