"""Défis anti-rejeu à usage unique et expiration de 60 secondes."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..stockage.database import DefiNonce

DUREE_NONCE_SECONDES = 60


def _en_utc(valeur: datetime) -> datetime:
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=UTC)
    return valeur.astimezone(UTC)


def creer_defi(db: Session, agent_id: str) -> tuple[bytes, datetime]:
    """Émet un nonce aléatoire de 32 octets valable 60 secondes."""

    nonce = secrets.token_bytes(32)
    expire_a = datetime.now(UTC) + timedelta(seconds=DUREE_NONCE_SECONDES)
    db.add(
        DefiNonce(
            id=str(uuid.uuid4()),
            agent_id=agent_id,
            nonce=nonce,
            expire_a=expire_a,
            utilise=False,
        )
    )
    db.commit()
    return nonce, expire_a


def consommer_defi(db: Session, agent_id: str, nonce: bytes) -> bool:
    """Consomme atomiquement un nonce; faux s'il est inconnu, rejoué ou expiré."""

    resultat = db.execute(
        update(DefiNonce)
        .where(
            DefiNonce.agent_id == agent_id,
            DefiNonce.nonce == nonce,
            DefiNonce.utilise.is_(False),
        )
        .values(utilise=True)
    )
    db.commit()
    if resultat.rowcount != 1:
        return False

    ligne = db.execute(
        select(DefiNonce).where(
            DefiNonce.agent_id == agent_id, DefiNonce.nonce == nonce
        )
    ).scalar_one_or_none()
    if ligne is None:
        return False
    return _en_utc(ligne.expire_a) > datetime.now(UTC)
