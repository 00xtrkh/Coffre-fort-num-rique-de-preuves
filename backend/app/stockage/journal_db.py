"""Dépôt PostgreSQL/SQLAlchemy du journal d'audit chaîné (F2/F6)."""

import hashlib
from datetime import UTC
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..securite.signatures import signer_journal
from .database import JournalAudit
from .journal import EvenementJournal

HASH_INITIAL = "0" * 64


def _identifiant(agent_id: UUID | None) -> str:
    return str(agent_id) if agent_id is not None else ""


class DepotJournalSQL:
    """Ajoute des entrées chaînées; la signature est active si configurée."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
        dernier = self.db.execute(
            select(JournalAudit).order_by(JournalAudit.id.desc()).limit(1)
        ).scalar_one_or_none()
        hash_precedent = dernier.hash_entree if dernier is not None else HASH_INITIAL

        canonique = "|".join(
            (
                hash_precedent,
                _identifiant(evenement.agent_id),
                evenement.action,
                evenement.ressource_id or "",
                evenement.horodatage.astimezone(UTC).isoformat(),
            )
        )
        hash_entree = hashlib.sha256(canonique.encode()).hexdigest()
        signature = signer_journal(hash_entree.encode())

        self.db.add(
            JournalAudit(
                agent_id=_identifiant(evenement.agent_id) or None,
                action=evenement.action,
                ressource_id=evenement.ressource_id,
                horodatage=evenement.horodatage,
                hash_precedent=hash_precedent,
                hash_entree=hash_entree,
                signature=signature,
            )
        )
        self.db.commit()
        return evenement
