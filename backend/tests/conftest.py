"""Configuration isolée des tests F3/F4."""

import base64
import os
import tempfile


def pytest_configure() -> None:
    # A repository-local .env may contain real secrets; tests always use their
    # own ephemeral values and never load that file.
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    # Les tests Aya ne doivent pas utiliser la base ou le stockage de production.
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["PROOF_MASTER_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
    os.environ["PROOF_STORAGE_DIR"] = tempfile.mkdtemp(prefix="preuves-tests-")
    os.environ["JOURNAL_ANCHOR_FILE"] = os.path.join(
        tempfile.mkdtemp(prefix="ancrages-tests-"), "journal.jsonl"
    )
    # Configuration F2 : gabarits, JWT et signature du journal.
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

    # P2 : moteur d'empreinte. SourceAFIS (Java) par défaut ; si Java ou les .jar sont
    # absents sur ce poste, les tests passent sur l'ancien moteur ORB avec un avertissement.
    # En CI, EXIGER_SOURCEAFIS=1 rend SourceAFIS obligatoire.
    if "EMPREINTE_MOTEUR" not in os.environ:
        from app.biometrie import empreinte_sourceafis

        if empreinte_sourceafis.disponible():
            os.environ["EMPREINTE_MOTEUR"] = "sourceafis"
        elif os.getenv("EXIGER_SOURCEAFIS") == "1":
            raise RuntimeError("SourceAFIS exigé (EXIGER_SOURCEAFIS=1) mais indisponible")
        else:
            import warnings

            warnings.warn(
                "SourceAFIS indisponible (Java ou backend/lib/sourceafis absent) : "
                "tests exécutés avec le moteur d'empreinte ORB",
                stacklevel=1,
            )
            os.environ["EMPREINTE_MOTEUR"] = "orb"
