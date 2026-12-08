"""Tests d'intégration exécutés seulement avec TEST_POSTGRESQL_URL dédié."""

import os
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import sleep
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.stockage.database import Base, JournalAudit, _installer_protections_journal
from app.stockage.migration_journal import appliquer_migration, preparer_migration
from app.stockage.journal import EvenementJournal
from app.stockage.journal_db import DepotJournalSQL, verifier_journal_sql

TEST_URL = os.getenv("TEST_POSTGRESQL_URL")
pytestmark = pytest.mark.skipif(
    not TEST_URL,
    reason="Définir TEST_POSTGRESQL_URL vers une base de test PostgreSQL dédiée.",
)


@pytest.fixture
def base_postgres(request):
    if not TEST_URL:
        pytest.skip("TEST_POSTGRESQL_URL absent")
    schema = f"f6_test_{uuid4().hex}"
    admin = create_engine(TEST_URL, isolation_level="READ COMMITTED")
    try:
        with admin.connect() as connexion:
            connexion.execute(text("SELECT 1"))
    except Exception:
        admin.dispose()
        pytest.skip("Serveur PostgreSQL TEST_POSTGRESQL_URL indisponible.")
    try:
        with admin.begin() as connexion:
            connexion.execute(text(f'CREATE SCHEMA "{schema}"'))
    except Exception:
        admin.dispose()
        pytest.fail("PostgreSQL joignable mais création du schéma de test refusée.")

    isolation = getattr(request, "param", "READ COMMITTED")
    engine = create_engine(
        TEST_URL,
        isolation_level=isolation,
        connect_args={"options": f"-csearch_path={schema}"},
        pool_size=4,
        max_overflow=0,
    )
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connexion:
            connexion.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def _evenement(numero: int) -> EvenementJournal:
    from datetime import UTC, datetime

    return EvenementJournal(
        agent_id=None,
        action="EXPORT",
        ressource_id=f"pg-{numero}",
        horodatage=datetime.now(UTC),
    )


@pytest.mark.parametrize("prepeupler", [False, True], ids=["table-vide", "table-alimentee"])
def test_postgres_serialise_deux_ecritures_et_relit_la_tete(
    base_postgres, prepeupler: bool
) -> None:
    Session = sessionmaker(bind=base_postgres, expire_on_commit=False)
    if prepeupler:
        with Session() as db:
            DepotJournalSQL(db, commit=False).ajouter(_evenement(0))
            db.commit()

    verrou_obtenu = Event()

    def deuxieme_ecriture() -> None:
        verrou_obtenu.set()
        with Session() as db:
            DepotJournalSQL(db, commit=False).ajouter(_evenement(2))
            db.commit()

    with ThreadPoolExecutor(max_workers=1) as pool, Session() as premiere:
        DepotJournalSQL(premiere, commit=False).ajouter(_evenement(1))
        seconde = pool.submit(deuxieme_ecriture)
        assert verrou_obtenu.wait(timeout=5)
        sleep(0.2)
        assert not seconde.done(), "La deuxième écriture n'a pas attendu le verrou."
        premiere.commit()
        seconde.result(timeout=10)

    with Session() as db:
        lignes = list(
            db.execute(select(JournalAudit).order_by(JournalAudit.id)).scalars()
        )
        assert len(lignes) == (3 if prepeupler else 2)
        assert all(
            lignes[position].hash_precedent == lignes[position - 1].hash_entree
            for position in range(1, len(lignes))
        )
        assert verifier_journal_sql(db).valide


@pytest.mark.parametrize(
    "base_postgres", ["REPEATABLE READ"], indirect=True, ids=["repeatable-read"]
)
def test_postgres_refuse_repeatable_read(base_postgres) -> None:
    Session = sessionmaker(bind=base_postgres)
    with Session() as db, pytest.raises(RuntimeError, match="READ COMMITTED"):
        DepotJournalSQL(db, commit=False).ajouter(_evenement(1))


def test_postgres_rollback_annule_ensemble_l_evenement_et_la_donnee(base_postgres) -> None:
    Session = sessionmaker(bind=base_postgres)
    with Session() as db:
        DepotJournalSQL(db, commit=False).ajouter(_evenement(1))
        db.rollback()
    with Session() as db:
        assert db.execute(select(JournalAudit)).scalars().all() == []


def test_postgres_commit_false_garde_la_trace_dans_la_transaction_metier(
    base_postgres,
) -> None:
    from app.stockage.database import Role

    Session = sessionmaker(bind=base_postgres)
    with Session() as db:
        db.add(Role(id=80, nom="ROLE_F6_TRANSACTION"))
        DepotJournalSQL(db, commit=False).ajouter(_evenement(1))
        db.commit()
    with Session() as db:
        assert db.get(Role, 80) is not None
        resultat = verifier_journal_sql(db)
        assert resultat.valide
        assert resultat.entrees_verifiees == 1


def test_postgres_migration_preserve_hashes_signatures_et_classe_legacy(
    base_postgres, monkeypatch
) -> None:
    from datetime import UTC, datetime

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.stockage.chaine_journal import calculer_hash_entree_legacy
    from app.stockage.journal import EvenementJournal

    cle = Ed25519PrivateKey.generate()
    publique = base64.urlsafe_b64encode(
        cle.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    ).decode()
    monkeypatch.setenv("JOURNAL_VERIFYING_KEYS", json.dumps({"pg-legacy": publique}))
    with base_postgres.begin() as connexion:
        connexion.exec_driver_sql("DROP TABLE journal_audit")
        connexion.exec_driver_sql(
            "CREATE TABLE journal_audit ("
            "id BIGINT PRIMARY KEY, agent_id VARCHAR(36), action VARCHAR(50) NOT NULL, "
            "ressource_id VARCHAR(64), horodatage TIMESTAMPTZ NOT NULL, "
            "hash_precedent VARCHAR(64) NOT NULL, hash_entree VARCHAR(64) NOT NULL, "
            "signature BYTEA NOT NULL)"
        )
        evenement = EvenementJournal(
            None, "EXPORT", "preuve-legacy", datetime(2026, 12, 8, tzinfo=UTC)
        )
        precedent = "0" * 64
        hash_entree = calculer_hash_entree_legacy(evenement, precedent)
        signature = cle.sign(hash_entree.encode("ascii"))
        connexion.execute(
            text(
                "INSERT INTO journal_audit VALUES "
                "(1, NULL, :action, :ressource, :date, :precedent, :hash, :signature)"
            ),
            {
                "action": evenement.action,
                "ressource": evenement.ressource_id,
                "date": evenement.horodatage,
                "precedent": precedent,
                "hash": hash_entree,
                "signature": signature,
            },
        )

    rapport = preparer_migration(base_postgres)
    assert rapport.lignes[0].format_version == 0
    assert rapport.lignes[0].signature_valide
    appliquer_migration(base_postgres, rapport)

    with base_postgres.connect() as connexion:
        ligne = connexion.execute(
            text(
                "SELECT format_version, signature_key_id, hash_entree, signature "
                "FROM journal_audit WHERE id = 1"
            )
        ).mappings().one()
    assert ligne["format_version"] == 0
    assert ligne["signature_key_id"] == "pg-legacy"
    assert ligne["hash_entree"] == hash_entree
    assert bytes(ligne["signature"]) == signature


def test_postgres_refuse_update_delete_et_truncate(base_postgres) -> None:
    from datetime import UTC, datetime

    from app.stockage.journal import EvenementJournal

    _installer_protections_journal(base_postgres)
    Session = sessionmaker(bind=base_postgres)
    with Session() as db:
        DepotJournalSQL(db, commit=False).ajouter(
            EvenementJournal(None, "EXPORT", "append-only", datetime.now(UTC))
        )
        db.commit()

    for requete in (
        "UPDATE journal_audit SET action = 'ALTERATION'",
        "DELETE FROM journal_audit",
    ):
        with Session() as db:
            with pytest.raises(DBAPIError, match="append-only"):
                db.execute(text(requete))
            db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        with base_postgres.begin() as connexion:
            connexion.exec_driver_sql("TRUNCATE journal_audit")
