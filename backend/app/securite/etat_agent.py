"""État d'un agent : statut, habilitation, verrouillage et compteur d'échecs."""

import os
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..stockage.database import Agent


def en_utc(valeur: datetime) -> datetime:
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=UTC)
    return valeur.astimezone(UTC)


def max_echecs() -> int:
    return int(os.getenv("AUTH_MAX_ECHECS", "5"))


def duree_verrou() -> int:
    return int(os.getenv("AUTH_DUREE_VERROU", "900"))


def agent_utilisable(agent: Agent | None) -> bool:
    if agent is None or agent.statut != "ACTIF":
        return False
    if agent.date_fin_habilitation is not None:
        if agent.date_fin_habilitation < date.today():
            return False
    if agent.verrouille_jusqua is not None:
        if en_utc(agent.verrouille_jusqua) > datetime.now(UTC):
            return False
    return True


def enregistrer_echec(db: Session, agent: Agent, *, commit: bool = True) -> None:
    db.execute(
        update(Agent)
        .where(Agent.id == agent.id)
        .values(echecs_consecutifs=Agent.echecs_consecutifs + 1)
    )
    db.flush()
    db.refresh(agent)
    if agent.echecs_consecutifs >= max_echecs():
        agent.verrouille_jusqua = datetime.now(UTC) + timedelta(
            seconds=duree_verrou()
        )
    if commit:
        db.commit()


def reinitialiser_echecs(
    db: Session, agent: Agent, *, commit: bool = True
) -> None:
    agent.echecs_consecutifs = 0
    agent.verrouille_jusqua = None
    if commit:
        db.commit()
