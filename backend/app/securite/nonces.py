"""Défis anti-rejeu à usage unique et expiration de 60 secondes."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, update
from sqlalchemy.orm import Session

from ..stockage.database import DefiNonce

DUREE_NONCE_SECONDES = 60


def _en_utc(valeur: datetime) -> datetime:
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=UTC)
    return valeur.astimezone(UTC)


def purger_defis_expires(db: Session, maintenant: datetime | None = None) -> int:
    """Supprime les nonces expirés ou déjà consommés.

    Un nonce consommé peut disparaître sans risque : une tentative de rejeu
    échoue aussi quand la ligne est absente de la table.
    """
    instant = maintenant or datetime.now(UTC)
    resultat = db.execute(
        delete(DefiNonce).where(
            or_(DefiNonce.expire_a <= instant, DefiNonce.utilise.is_(True))
        )
    )
    return resultat.rowcount or 0


def creer_defi(db: Session, agent_id: str) -> tuple[bytes, datetime]:
    """Émet un nonce aléatoire de 32 octets valable 60 secondes."""

    nonce = secrets.token_bytes(32)
    maintenant = datetime.now(UTC)
    expire_a = maintenant + timedelta(seconds=DUREE_NONCE_SECONDES)
    purger_defis_expires(db, maintenant)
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

    maintenant = datetime.now(UTC)
    # RETURNING lit l'échéance dans la même instruction atomique que la
    # consommation : une purge concurrente des nonces déjà consommés ne peut
    # pas faire échouer une authentification légitime.
    expire_a = db.execute(
        update(DefiNonce)
        .where(
            DefiNonce.agent_id == agent_id,
            DefiNonce.nonce == nonce,
            DefiNonce.utilise.is_(False),
        )
        .values(utilise=True)
        .returning(DefiNonce.expire_a)
        .execution_options(synchronize_session=False)
    ).scalar_one_or_none()
    db.commit()
    if expire_a is None:
        return False
    return _en_utc(expire_a) > maintenant
