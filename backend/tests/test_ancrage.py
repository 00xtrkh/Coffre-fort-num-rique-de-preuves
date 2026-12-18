import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.stockage.ancrage import AncrageFichier
from app.stockage.audit_service import verifier_audit_complet
from app.stockage.chaine_journal import GENESIS_HASH
from app.stockage.database import Base, JournalAudit
from app.stockage.journal import EvenementJournal
from app.stockage.journal_db import DepotJournalSQL, ancrer_tete_periodiquement


def _graine(cle: Ed25519PrivateKey) -> str:
    brut = cle.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    return base64.urlsafe_b64encode(brut).decode()


def _publique(cle: Ed25519PrivateKey) -> str:
    brut = cle.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return base64.urlsafe_b64encode(brut).decode()


def test_ancrages_persistants_successifs_et_reprise_apres_interruption(
    tmp_path, monkeypatch
) -> None:
    chemin = tmp_path / "journal.jsonl"
    store = AncrageFichier(chemin)
    first = store.enregistrer(None, GENESIS_HASH)
    original = store._ecrire_tete

    def panne_apres_append(ancrage):
        if ancrage.sequence == 2:
            raise OSError("interruption simulée après fsync du journal")
        original(ancrage)

    monkeypatch.setattr(store, "_ecrire_tete", panne_apres_append)
    with pytest.raises(OSError, match="interruption simulée"):
        store.enregistrer(1, "a" * 64)

    monkeypatch.setattr(store, "_ecrire_tete", original)
    second = store.enregistrer(1, "a" * 64)
    relu = AncrageFichier(chemin).verifier()

    assert first.sequence == 1
    assert second.sequence == 2
    assert relu.valide
    assert relu.nombre == 2
    assert relu.dernier.hash_tete == "a" * 64


def test_ecritures_concurrentes_du_meme_point_ne_creent_pas_de_doublon(tmp_path) -> None:
    store = AncrageFichier(tmp_path / "journal.jsonl")

    def ecrire(_):
        return store.enregistrer(None, GENESIS_HASH).sequence

    with ThreadPoolExecutor(max_workers=8) as pool:
        sequences = list(pool.map(ecrire, range(16)))

    assert sequences == [1] * 16
    assert store.verifier().nombre == 1


@pytest.mark.parametrize("corruption", ["contenu", "suppression"])
def test_detecte_modification_ou_suppression_du_dernier_ancrage(
    tmp_path, corruption: str
) -> None:
    chemin = tmp_path / "journal.jsonl"
    store = AncrageFichier(chemin)
    store.enregistrer(None, GENESIS_HASH)
    store.enregistrer(1, "b" * 64)

    if corruption == "contenu":
        texte = chemin.read_text(encoding="utf-8")
        chemin.write_text(texte.replace("b" * 64, "c" * 64, 1), encoding="utf-8")
    else:
        lignes = chemin.read_bytes().splitlines(keepends=True)
        chemin.write_bytes(b"".join(lignes[:-1]))

    resultat = store.verifier()
    assert not resultat.valide
    assert resultat.position_erreur is not None


def test_rotation_de_cle_garde_les_anciennes_signatures_verifiables(
    tmp_path, monkeypatch
) -> None:
    ancienne = Ed25519PrivateKey.generate()
    actuelle = Ed25519PrivateKey.generate()
    chemin = tmp_path / "journal.jsonl"
    monkeypatch.setenv("JOURNAL_ANCHOR_SIGNING_KEY", _graine(ancienne))
    monkeypatch.setenv("JOURNAL_ANCHOR_SIGNING_KEY_ID", "anchor-2025")
    store = AncrageFichier(chemin)
    store.enregistrer(None, GENESIS_HASH)

    monkeypatch.setenv("JOURNAL_ANCHOR_SIGNING_KEY", _graine(actuelle))
    monkeypatch.setenv("JOURNAL_ANCHOR_SIGNING_KEY_ID", "anchor-2026")
    monkeypatch.setenv(
        "JOURNAL_ANCHOR_VERIFYING_KEYS",
        json.dumps({"anchor-2025": _publique(ancienne)}),
    )
    store.enregistrer(1, "d" * 64)

    resultat = store.verifier()
    assert resultat.valide
    assert [ancrage.signature_key_id for ancrage in resultat.ancrages] == [
        "anchor-2025",
        "anchor-2026",
    ]


def test_ancrage_detecte_la_suppression_de_la_queue_postgresql(tmp_path) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    store = AncrageFichier(tmp_path / "journal.jsonl")
    with Session() as db:
        evenement = EvenementJournal(
            None, "DEPOT_PREUVE", "preuve-1", datetime.now(UTC)
        )
        DepotJournalSQL(db).ajouter(evenement)
        db.commit()
        ancrer_tete_periodiquement(db, store)
        db.execute(delete(JournalAudit))
        db.commit()

        resultat = verifier_audit_complet(db, store)

    assert not resultat.valide
    assert resultat.type_anomalie == "ANCRAGE_JOURNAL_DIVERGENT"
    engine.dispose()
