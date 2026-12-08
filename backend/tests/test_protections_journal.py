from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError

from app.stockage.database import JournalAudit, SessionLocal, init_db
from app.stockage.journal import EvenementJournal
from app.stockage.journal_db import DepotJournalSQL


def test_journal_refuse_update_et_delete_sql_ordinaires() -> None:
    init_db()
    with SessionLocal() as db:
        DepotJournalSQL(db).ajouter(
            EvenementJournal(None, "EXPORT", "append-only-test", datetime.now(UTC))
        )
        db.commit()
        ligne = db.execute(
            select(JournalAudit)
            .where(JournalAudit.ressource_id == "append-only-test")
            .order_by(JournalAudit.id.desc())
        ).scalar_one()
        identifiant = ligne.id

        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(
                update(JournalAudit)
                .where(JournalAudit.id == identifiant)
                .values(action="ALTERATION")
            )
        db.rollback()

        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(delete(JournalAudit).where(JournalAudit.id == identifiant))
        db.rollback()
