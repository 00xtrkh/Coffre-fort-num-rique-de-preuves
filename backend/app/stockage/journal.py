import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

_FORMAT_ACTION = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")


@dataclass(frozen=True, slots=True)
class EvenementJournal:
    agent_id: UUID | None
    action: str
    ressource_id: str | None
    horodatage: datetime


class DepotJournal(Protocol):
    def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
        """Enregistre l'événement et renvoie l'événement enregistré."""
        ...


def ecrire_journal(
    agent_id: UUID | None,
    action: str,
    ressource_id: str | None = None,
    *,
    repository: DepotJournal,
) -> EvenementJournal:
    """Valide et horodate un événement, puis le confie au dépôt fourni."""
    if agent_id is not None and not isinstance(agent_id, UUID):
        raise TypeError("agent_id doit être un UUID ou None.")

    if not isinstance(action, str):
        raise TypeError("action doit être une chaîne.")
    if not 1 <= len(action) <= 50:
        raise ValueError("action doit contenir entre 1 et 50 caractères.")
    if not _FORMAT_ACTION.fullmatch(action):
        raise ValueError("action doit respecter la convention MAJUSCULES_AVEC_UNDERSCORES.")

    if ressource_id is not None and not isinstance(ressource_id, str):
        raise TypeError("ressource_id doit être une chaîne ou None.")
    if ressource_id is not None and len(ressource_id) > 64:
        raise ValueError("ressource_id doit contenir au maximum 64 caractères.")

    evenement = EvenementJournal(
        agent_id=agent_id,
        action=action,
        ressource_id=ressource_id,
        horodatage=datetime.now(UTC),
    )
    return repository.ajouter(evenement)
