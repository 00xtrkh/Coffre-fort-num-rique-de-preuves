"""État d'un agent : statut, habilitation, verrouillage et compteur d'échecs."""

import os
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import and_, case, or_, update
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
    """Incrémente les échecs sans jamais prolonger un verrou déjà actif.

    La mise à jour conditionnelle empêche un appel non authentifié de prolonger
    indéfiniment le verrouillage d'un agent déjà bloqué. Le verrou n'est posé
    qu'au franchissement du seuil, dans la même instruction SQL.
    """
    maintenant = datetime.now(UTC)
    db.refresh(agent)
    if agent.verrouille_jusqua is not None and en_utc(agent.verrouille_jusqua) > maintenant:
        return
    # Un verrou expiré repart d'un compteur neuf : une seule nouvelle erreur
    # ne doit pas re-verrouiller immédiatement le compte.
    verrou_expire = and_(
        Agent.verrouille_jusqua.is_not(None),
        Agent.verrouille_jusqua <= maintenant,
    )
    nouveau_total = case(
        (verrou_expire, 1),
        else_=Agent.echecs_consecutifs + 1,
    )
    db.execute(
        update(Agent)
        .where(
            Agent.id == agent.id,
            or_(
                Agent.verrouille_jusqua.is_(None),
                Agent.verrouille_jusqua <= maintenant,
            ),
        )
        .values(
            echecs_consecutifs=nouveau_total,
            verrouille_jusqua=case(
                (
                    nouveau_total >= max_echecs(),
                    maintenant + timedelta(seconds=duree_verrou()),
                ),
                else_=None,
            ),
        )
        .execution_options(synchronize_session=False)
    )
    db.flush()
    db.refresh(agent)
    if commit:
        db.commit()


def reinitialiser_echecs(
    db: Session, agent: Agent, *, commit: bool = True
) -> None:
    agent.echecs_consecutifs = 0
    agent.verrouille_jusqua = None
    if commit:
        db.commit()
