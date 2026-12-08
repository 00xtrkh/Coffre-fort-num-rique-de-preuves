"""Dépôt PostgreSQL/SQLAlchemy du journal d'audit chaîné (F2/F6)."""

import hashlib
from datetime import UTC
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..securite.signatures import signer_journal
from .database import JournalAudit
from .journal import EvenementJournal

HASH_INITIAL = "0" * 64


def _identifiant(agent_id: UUID | None) -> str:
    return str(agent_id) if agent_id is not None else ""


class DepotJournalSQL:
    """Ajoute des entrées chaînées; la signature est active si configurée."""

    def __init__(self, db: Session, *, commit: bool = True) -> None:
        self.db = db
        self.commit = commit

    def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
        # Verrou transactionnel commun à toutes les écritures du journal : la
        # lecture de la tête et l'insertion doivent former une section critique.
        # PostgreSQL libère ce verrou à la fin de la transaction, y compris en
        # mode commit=False où l'appelant ajoute aussi ses écritures métier.
        if self.db.bind is not None and self.db.bind.dialect.name == "postgresql":
            self.db.execute(text("SELECT pg_advisory_xact_lock(4814669895268898)"))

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
        self.db.flush()
        if self.commit:
            self.db.commit()
        return evenement
