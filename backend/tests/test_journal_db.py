import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.stockage.chaine_journal import (
    VERSION_FORMAT_CANONIQUE,
    VERSION_FORMAT_LEGACY,
    calculer_hash_entree,
    calculer_hash_entree_legacy,
)
from app.stockage.database import Base, JournalAudit, Role
from app.stockage.journal import EvenementJournal
from app.stockage.journal_db import (
    DepotJournalSQL,
    charger_cles_publiques_journal,
    verifier_journal_sql,
)


def _evenement(position: int) -> EvenementJournal:
    return EvenementJournal(
        agent_id=None,
        action="EXPORT",
        ressource_id=f"preuve-{position}",
        horodatage=datetime(2026, 12, 5, 12, 0, position, tzinfo=UTC),
    )


def _graine(cle: Ed25519PrivateKey) -> str:
    return base64.urlsafe_b64encode(
        cle.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
    ).decode()


def _publique(cle: Ed25519PrivateKey) -> str:
    return base64.urlsafe_b64encode(
        cle.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    ).decode()


def _ajouter_entree(
    db,
    evenement: EvenementJournal,
    version: int,
    identifiant_cle: str,
    cle: Ed25519PrivateKey,
    precedent: str,
) -> str:
    calculer = (
        calculer_hash_entree_legacy
        if version == VERSION_FORMAT_LEGACY
        else calculer_hash_entree
    )
    hash_entree = calculer(evenement, precedent)
    db.add(
        JournalAudit(
            agent_id=None,
            action=evenement.action,
            ressource_id=evenement.ressource_id,
            horodatage=evenement.horodatage,
            hash_precedent=precedent,
            hash_entree=hash_entree,
            signature=cle.sign(hash_entree.encode("ascii")),
            format_version=version,
            signature_key_id=identifiant_cle,
        )
    )
    db.flush()
    return hash_entree


def test_depot_sql_emploie_le_hash_canonique_et_signe() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    with Session() as db:
        evenement = _evenement(1)
        DepotJournalSQL(db).ajouter(evenement)
        db.commit()
        ligne = db.execute(select(JournalAudit)).scalar_one()
        resultat = verifier_journal_sql(db)

    assert ligne.hash_precedent == "0" * 64
    assert ligne.signature
    assert ligne.format_version == VERSION_FORMAT_CANONIQUE
    assert ligne.signature_key_id == "test-ephemeral"
    assert resultat.valide
    engine.dispose()


def test_refuse_signature_absente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOURNAL_SIGNING_KEY")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db, pytest.raises(ValueError, match="JOURNAL_SIGNING_KEY"):
        DepotJournalSQL(db).ajouter(_evenement(1))

    engine.dispose()


def test_verification_refuse_signature_vide() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        DepotJournalSQL(db).ajouter(_evenement(1))
        db.flush()
        db.execute(
            JournalAudit.__table__.update().values(signature=b"")
        )
        resultat = verifier_journal_sql(db)

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "signature" in resultat.erreur
    engine.dispose()


def test_verification_refuse_signature_non_vide_alteree() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        DepotJournalSQL(db).ajouter(_evenement(1))
        db.flush()
        ligne = db.execute(select(JournalAudit)).scalar_one()
        signature = bytearray(ligne.signature)
        signature[0] ^= 1
        ligne.signature = bytes(signature)
        db.commit()
        resultat = verifier_journal_sql(db)

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "signature" in resultat.erreur
    engine.dispose()


def test_verification_refuse_une_cle_publique_incorrecte() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        DepotJournalSQL(db).ajouter(_evenement(1))
        db.flush()
        resultat = verifier_journal_sql(db, cle_publique=b"x" * 32)

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "signature" in resultat.erreur
    engine.dispose()


def test_verifie_un_historique_legacy_signe(monkeypatch: pytest.MonkeyPatch) -> None:
    ancienne = Ed25519PrivateKey.generate()
    monkeypatch.delenv("JOURNAL_VERIFYING_KEY", raising=False)
    monkeypatch.setenv(
        "JOURNAL_VERIFYING_KEYS", json.dumps({"legacy-2025": _publique(ancienne)})
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        precedent = "0" * 64
        for position in range(1, 3):
            precedent = _ajouter_entree(
                db,
                _evenement(position),
                VERSION_FORMAT_LEGACY,
                "legacy-2025",
                ancienne,
                precedent,
            )
        db.commit()
        resultat = verifier_journal_sql(db)

    assert resultat.valide
    assert resultat.entrees_verifiees == 2
    engine.dispose()


def test_verifie_une_chaine_legacy_et_canonique_apres_rotation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ancienne = Ed25519PrivateKey.generate()
    actuelle = Ed25519PrivateKey.generate()
    monkeypatch.delenv("JOURNAL_VERIFYING_KEY", raising=False)
    monkeypatch.delenv("JOURNAL_LEGACY_VERIFYING_KEY", raising=False)
    monkeypatch.setenv("JOURNAL_SIGNING_KEY", _graine(actuelle))
    monkeypatch.setenv("JOURNAL_SIGNING_KEY_ID", "cle-2026")
    monkeypatch.setenv(
        "JOURNAL_VERIFYING_KEYS",
        json.dumps(
            {"cle-2025": _publique(ancienne), "cle-2026": _publique(actuelle)}
        ),
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        precedent = _ajouter_entree(
            db,
            _evenement(1),
            VERSION_FORMAT_LEGACY,
            "cle-2025",
            ancienne,
            "0" * 64,
        )
        DepotJournalSQL(db).ajouter(_evenement(2))
        db.commit()
        lignes = list(
            db.execute(select(JournalAudit).order_by(JournalAudit.id)).scalars()
        )
        resultat = verifier_journal_sql(db)

    assert lignes[0].format_version == VERSION_FORMAT_LEGACY
    assert lignes[1].format_version == VERSION_FORMAT_CANONIQUE
    assert lignes[1].hash_precedent == precedent
    assert lignes[1].signature_key_id == "cle-2026"
    assert resultat.valide
    assert resultat.entrees_verifiees == 2
    engine.dispose()


def test_cle_legacy_sans_identifiant_ne_collisionne_pas_avec_id_actif(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ancienne = Ed25519PrivateKey.generate()
    actuelle = Ed25519PrivateKey.generate()
    monkeypatch.delenv("JOURNAL_VERIFYING_KEY", raising=False)
    monkeypatch.delenv("JOURNAL_VERIFYING_KEYS", raising=False)
    monkeypatch.setenv("JOURNAL_SIGNING_KEY", _graine(actuelle))
    monkeypatch.setenv("JOURNAL_SIGNING_KEY_ID", "legacy")
    monkeypatch.setenv("JOURNAL_LEGACY_VERIFYING_KEY", _publique(ancienne))

    cles = charger_cles_publiques_journal()

    assert cles["legacy"] == actuelle.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    assert cles["__legacy_sans_identifiant__"] == ancienne.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def test_signature_legacy_absente_est_non_verifiable() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        evenement = _evenement(1)
        db.add(
            JournalAudit(
                agent_id=None,
                action=evenement.action,
                ressource_id=evenement.ressource_id,
                horodatage=evenement.horodatage,
                hash_precedent="0" * 64,
                hash_entree=calculer_hash_entree_legacy(evenement, "0" * 64),
                signature=b"",
                format_version=VERSION_FORMAT_LEGACY,
                signature_key_id=None,
            )
        )
        db.commit()
        resultat = verifier_journal_sql(db)

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "historique absente" in resultat.erreur
    engine.dispose()


def test_depot_sql_accepte_une_transaction_sqlite_deja_ecrivante() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        db.add(Role(id=90, nom="ROLE_TRANSACTION_TEST"))
        db.flush()
        DepotJournalSQL(db).ajouter(_evenement(1))
        db.commit()
        assert verifier_journal_sql(db).valide

    engine.dispose()


def test_depot_sql_serialize_les_ecritures_concurrentes(tmp_path) -> None:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'journal.db'}",
        connect_args={"check_same_thread": False, "timeout": 20},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def ecrire(position: int) -> None:
        with Session() as db:
            DepotJournalSQL(db).ajouter(_evenement(position))
            db.commit()

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(ecrire, range(1, 13)))

    with Session() as db:
        lignes = list(db.execute(select(JournalAudit).order_by(JournalAudit.id)).scalars())
        assert len(lignes) == 12
        assert lignes[0].hash_precedent == "0" * 64
        assert all(lignes[i].hash_precedent == lignes[i - 1].hash_entree
                   for i in range(1, len(lignes)))
        assert verifier_journal_sql(db).valide
    engine.dispose()
