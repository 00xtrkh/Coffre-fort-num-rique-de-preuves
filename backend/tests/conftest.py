"""Configuration isolée des tests F3/F4."""

import base64
import os
import tempfile


def pytest_configure() -> None:
    # Les tests Aya ne doivent pas utiliser la base ou le stockage de production.
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["PROOF_MASTER_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
    os.environ["PROOF_STORAGE_DIR"] = tempfile.mkdtemp(prefix="preuves-tests-")
