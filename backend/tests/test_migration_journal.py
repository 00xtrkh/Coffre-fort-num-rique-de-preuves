import base64
import json
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import create_engine, inspect, text

from app.stockage.chaine_journal import (
    VERSION_FORMAT_CANONIQUE,
    VERSION_FORMAT_LEGACY,
    calculer_hash_entree,
    calculer_hash_entree_legacy,
)
from app.stockage.journal import EvenementJournal
from app.stockage.migration_journal import appliquer_migration, preparer_migration


def _public(cle: Ed25519PrivateKey) -> str:
    return base64.urlsafe_b64encode(
        cle.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    ).decode()


def test_migration_classe_legacy_et_canonique_sans_recrire_hash_ni_signature(
    monkeypatch, tmp_path
) -> None:
    legacy = Ed25519PrivateKey.generate()
    current = Ed25519PrivateKey.generate()
    monkeypatch.setenv(
        "JOURNAL_VERIFYING_KEYS",
        json.dumps({"legacy-2025": _public(legacy), "current-2026": _public(current)}),
    )
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as db:
        db.exec_driver_sql(
            "CREATE TABLE journal_audit ("
            "id INTEGER PRIMARY KEY, agent_id VARCHAR(36), action VARCHAR(50) NOT NULL, "
            "ressource_id VARCHAR(64), horodatage DATETIME NOT NULL, "
            "hash_precedent VARCHAR(64) NOT NULL, hash_entree VARCHAR(64) NOT NULL, "
            "signature BLOB NOT NULL)"
        )

    with engine.begin() as db:
        precedent = "0" * 64
        hashes = []
        signatures = []
        for position, (version, identifiant, cle, calculer) in enumerate(
            (
                (
                    VERSION_FORMAT_LEGACY,
                    "legacy-2025",
                    legacy,
                    calculer_hash_entree_legacy,
                ),
                (
                    VERSION_FORMAT_CANONIQUE,
                    "current-2026",
                    current,
                    calculer_hash_entree,
                ),
            ),
            start=1,
        ):
            evenement = EvenementJournal(
                agent_id=None,
                action="EXPORT",
                ressource_id=f"historique-{position}",
                horodatage=datetime(2026, 1, position, tzinfo=UTC),
            )
            hash_entree = calculer(evenement, precedent)
            signature = cle.sign(hash_entree.encode("ascii"))
            db.execute(
                text(
                    "INSERT INTO journal_audit "
                    "(id, agent_id, action, ressource_id, horodatage, hash_precedent, "
                    "hash_entree, signature) VALUES "
                    "(:id, NULL, :action, :ressource, :date, :precedent, :hash, :signature)"
                ),
                {
                    "id": position,
                    "action": evenement.action,
                    "ressource": evenement.ressource_id,
                    "date": evenement.horodatage.isoformat(),
                    "precedent": precedent,
                    "hash": hash_entree,
                    "signature": signature,
                },
            )
            hashes.append(hash_entree)
            signatures.append(signature)
            precedent = hash_entree

    avant = preparer_migration(engine)
    assert avant.colonnes_a_ajouter == ("format_version", "signature_key_id")
    assert [ligne.format_version for ligne in avant.lignes] == [0, 1]
    assert [ligne.signature_key_id for ligne in avant.lignes] == [
        "legacy-2025",
        "current-2026",
    ]
    assert all(ligne.signature_valide for ligne in avant.lignes)

    appliquer_migration(engine, avant)

    with engine.connect() as db:
        apres = list(
            db.execute(
                text(
                    "SELECT format_version, signature_key_id, hash_entree, signature "
                    "FROM journal_audit ORDER BY id"
                )
            ).mappings()
        )
    assert [row["format_version"] for row in apres] == [0, 1]
    assert [row["signature_key_id"] for row in apres] == [
        "legacy-2025",
        "current-2026",
    ]
    assert [row["hash_entree"] for row in apres] == hashes
    assert [bytes(row["signature"]) for row in apres] == signatures
    engine.dispose()


def test_migration_refuse_un_hash_incoherent_deja_versionne(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'version-incoherente.db'}")
    with engine.begin() as db:
        db.exec_driver_sql(
            "CREATE TABLE journal_audit ("
            "id INTEGER PRIMARY KEY, agent_id VARCHAR(36), action VARCHAR(50) NOT NULL, "
            "ressource_id VARCHAR(64), horodatage DATETIME NOT NULL, "
            "hash_precedent VARCHAR(64) NOT NULL, hash_entree VARCHAR(64) NOT NULL, "
            "signature BLOB NOT NULL, format_version SMALLINT, signature_key_id VARCHAR(64))"
        )
        db.execute(
            text(
                "INSERT INTO journal_audit VALUES "
                "(1, NULL, 'EXPORT', 'preuve-1', :date, :precedent, :hash, :signature, 1, 'v1')"
            ),
            {
                "date": datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
                "precedent": "0" * 64,
                "hash": "a" * 64,
                "signature": b"signature-preservee",
            },
        )

    rapport = preparer_migration(engine)
    assert rapport.hashes_incoherents == (1,)
    assert rapport.signatures_invalides == (1,)
    with pytest.raises(RuntimeError, match="hashes incohérents"):
        appliquer_migration(engine, rapport)
    engine.dispose()


def test_migration_refuse_si_une_ligne_change_apres_l_apercu(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'apercu-perime.db'}")
    with engine.begin() as db:
        db.exec_driver_sql(
            "CREATE TABLE journal_audit ("
            "id INTEGER PRIMARY KEY, agent_id VARCHAR(36), action VARCHAR(50) NOT NULL, "
            "ressource_id VARCHAR(64), horodatage DATETIME NOT NULL, "
            "hash_precedent VARCHAR(64) NOT NULL, hash_entree VARCHAR(64) NOT NULL, "
            "signature BLOB NOT NULL)"
        )
        evenement = EvenementJournal(
            agent_id=None,
            action="EXPORT",
            ressource_id="preuve-1",
            horodatage=datetime(2026, 1, 1, tzinfo=UTC),
        )
        precedent = "0" * 64
        hash_entree = calculer_hash_entree(evenement, precedent)
        db.execute(
            text(
                "INSERT INTO journal_audit VALUES "
                "(1, NULL, :action, :ressource, :date, :precedent, :hash, :signature)"
            ),
            {
                "action": evenement.action,
                "ressource": evenement.ressource_id,
                "date": evenement.horodatage.isoformat(),
                "precedent": precedent,
                "hash": hash_entree,
                "signature": b"signature-preservee",
            },
        )

    rapport = preparer_migration(engine)
    with engine.begin() as db:
        db.execute(text("UPDATE journal_audit SET action = 'CONSULTATION' WHERE id = 1"))

    with pytest.raises(RuntimeError, match="Le journal a changé"):
        appliquer_migration(engine, rapport)
    with engine.connect() as db:
        colonnes = {col["name"] for col in inspect(db).get_columns("journal_audit")}
    assert "format_version" not in colonnes
    engine.dispose()
