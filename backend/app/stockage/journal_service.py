"""Écriture d'un événement dans le journal d'audit chaîné."""

from uuid import UUID

from sqlalchemy.orm import Session

from .database import Agent
from .journal import ecrire_journal
from .journal_db import DepotJournalSQL


def journaliser(
    db: Session,
    agent: Agent | None,
    action: str,
    ressource_id: str | None = None,
    *,
    commit: bool = True,
) -> None:
    agent_id = UUID(agent.id) if agent is not None else None
    ecrire_journal(
        agent_id,
        action,
        ressource_id,
        repository=DepotJournalSQL(db, commit=False),
    )
    if commit:
        db.commit()
