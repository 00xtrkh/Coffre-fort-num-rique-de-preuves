"""Routes F2 : authentification biométrique 1:1, anti-rejeu et JWT."""

import base64
import os
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..biometrie.erreurs import QualiteInsuffisante
from ..decision.authentification import evaluer
from ..securite.chiffrement import dechiffrer_gabarit
from ..securite.jetons import creer_jeton, duree_jeton_secondes
from ..securite.nonces import consommer_defi, creer_defi
from ..securite.signatures import message_a_signer, verifier_signature
from ..stockage.database import Agent, GabaritBiometrique, get_db
from ..stockage.journal import ecrire_journal
from ..stockage.journal_db import DepotJournalSQL

router = APIRouter(prefix="/auth", tags=["auth"])

MESSAGE_GENERIQUE = "Authentification refusée"


class DemandeDefi(BaseModel):
    agent_id: str


class ReponseDefi(BaseModel):
    agent_id: str
    nonce: str
    expire_a: datetime


class ReponseAuth(BaseModel):
    jeton: str
    type: str = "Bearer"
    expire_dans: int
    role: str
    pseudonyme: str


def _en_utc(valeur: datetime) -> datetime:
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=UTC)
    return valeur.astimezone(UTC)


def _decoder_base64url(valeur: str) -> bytes:
    donnees = valeur.encode()
    reste = len(donnees) % 4
    if reste:
        donnees += b"=" * (4 - reste)
    return base64.urlsafe_b64decode(donnees)


def _max_echecs() -> int:
    return int(os.getenv("AUTH_MAX_ECHECS", "5"))


def _duree_verrou() -> int:
    return int(os.getenv("AUTH_DUREE_VERROU", "900"))


def _agent_utilisable(agent: Agent | None) -> bool:
    if agent is None or agent.statut != "ACTIF":
        return False
    if agent.date_fin_habilitation is not None:
        if agent.date_fin_habilitation < date.today():
            return False
    if agent.verrouille_jusqua is not None:
        if _en_utc(agent.verrouille_jusqua) > datetime.now(UTC):
            return False
    return True


def _journaliser(db: Session, agent: Agent | None, action: str) -> None:
    agent_id = UUID(agent.id) if agent is not None else None
    ecrire_journal(agent_id, action, repository=DepotJournalSQL(db))


def _enregistrer_echec(db: Session, agent: Agent) -> None:
    db.execute(
        update(Agent)
        .where(Agent.id == agent.id)
        .values(echecs_consecutifs=Agent.echecs_consecutifs + 1)
    )
    db.commit()
    db.refresh(agent)
    if agent.echecs_consecutifs >= _max_echecs():
        agent.verrouille_jusqua = datetime.now(UTC) + timedelta(
            seconds=_duree_verrou()
        )
        db.commit()


def _reinitialiser_echecs(db: Session, agent: Agent) -> None:
    agent.echecs_consecutifs = 0
    agent.verrouille_jusqua = None
    db.commit()


def _refuser(db: Session, agent: Agent | None, action: str = "AUTH_REFUS") -> None:
    if agent is not None:
        _enregistrer_echec(db, agent)
    _journaliser(db, agent, action)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
    )


def _charger_gabarits(db: Session, agent_id: str) -> dict[str, bytes]:
    lignes = db.execute(
        select(GabaritBiometrique).where(GabaritBiometrique.agent_id == agent_id)
    ).scalars()
    return {
        ligne.modalite: dechiffrer_gabarit(ligne.gabarit_chiffre, ligne.iv)
        for ligne in lignes
    }


@router.post("/defi", response_model=ReponseDefi)
def obtenir_defi(
    demande: DemandeDefi, db: Annotated[Session, Depends(get_db)]
) -> ReponseDefi:
    agent = db.get(Agent, demande.agent_id)
    if not _agent_utilisable(agent):
        _refuser(db, agent)

    nonce, expire_a = creer_defi(db, agent.id)
    return ReponseDefi(
        agent_id=agent.id,
        nonce=base64.urlsafe_b64encode(nonce).decode(),
        expire_a=expire_a,
    )


@router.post("/verifier", response_model=ReponseAuth)
async def verifier(
    agent_id: Annotated[str, Form()],
    nonce: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    visage: Annotated[UploadFile, File()],
    empreinte: Annotated[UploadFile, File()],
    db: Annotated[Session, Depends(get_db)],
) -> ReponseAuth:
    agent = db.get(Agent, agent_id)
    if not _agent_utilisable(agent):
        _refuser(db, agent)

    try:
        nonce_bytes = _decoder_base64url(nonce)
        signature_bytes = _decoder_base64url(signature)
    except Exception:
        _refuser(db, agent)

    if not consommer_defi(db, agent.id, nonce_bytes):
        _journaliser(db, agent, "AUTH_REJEU")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
        )

    captures = {
        "VISAGE": await visage.read(),
        "EMPREINTE": await empreinte.read(),
    }
    message = message_a_signer(
        nonce_bytes, captures["VISAGE"], captures["EMPREINTE"]
    )
    if not verifier_signature(agent.cle_publique, message, signature_bytes):
        _refuser(db, agent)

    try:
        resultat = evaluer(_charger_gabarits(db, agent.id), captures)
    except QualiteInsuffisante as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Capture invalide"
        ) from exc

    if not resultat.accepte:
        _refuser(db, agent)

    _reinitialiser_echecs(db, agent)
    jeton = creer_jeton(agent)
    _journaliser(db, agent, "AUTH_OK")
    return ReponseAuth(
        jeton=jeton,
        expire_dans=duree_jeton_secondes(),
        role=agent.role.nom,
        pseudonyme=agent.pseudonyme,
    )
