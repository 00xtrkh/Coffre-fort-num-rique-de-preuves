"""Routes F8 : méthode alternative non biométrique (mode dégradé)."""

import base64
import os
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..securite.chiffrement import ErreurChiffrement, dechiffrer_secret
from ..securite.etat_agent import (
    agent_utilisable,
    en_utc,
    enregistrer_echec,
    reinitialiser_echecs,
)
from ..securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
)
from ..securite.mot_de_passe import verifier as verifier_mot_de_passe
from ..securite.nonces import consommer_defi
from ..securite.rbac import exiger_role
from ..securite.signatures import verifier_signature
from ..securite.totp import verifier_code
from ..stockage.database import (
    AccesAlternatif,
    Agent,
    DemandeAccesAlterne,
    get_db,
)
from ..stockage.journal_service import journaliser

router = APIRouter(prefix="/auth/alternatif", tags=["auth-alternatif"])

MESSAGE_GENERIQUE = "Accès alternatif refusé"


class DemandeAcces(BaseModel):
    agent_id: str
    motif: str = Field(min_length=1, max_length=255)


class ReponseDemande(BaseModel):
    demande_id: str
    statut: str
    expire_a: datetime


class DecisionDemande(BaseModel):
    decision: Literal["APPROUVER", "REFUSER"]


class ReponseDecision(BaseModel):
    demande_id: str
    statut: str


class ReponseSession(BaseModel):
    jeton: str
    type: str = "Bearer"
    expire_dans: int
    portee: str
    role: str
    pseudonyme: str


def _ttl_demande() -> int:
    return int(os.getenv("AUTH_ALTERNE_TTL_DEMANDE", "600"))


def _quota() -> int:
    return int(os.getenv("AUTH_ALTERNE_QUOTA", "1"))


def _duree_jeton() -> int:
    return int(os.getenv("AUTH_ALTERNE_DUREE_JETON", "120"))


def _decoder_base64url(valeur: str) -> bytes:
    donnees = valeur.encode()
    reste = len(donnees) % 4
    if reste:
        donnees += b"=" * (4 - reste)
    return base64.urlsafe_b64decode(donnees)


def _refuser(
    db: Session, agent: Agent | None, ressource_id: str | None = None
) -> None:
    if agent is not None:
        enregistrer_echec(db, agent)
    journaliser(db, agent, "ACCES_ALTERNATIF_REFUS", ressource_id)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
    )


@router.post(
    "/demande", response_model=ReponseDemande, status_code=status.HTTP_201_CREATED
)
def demander(
    payload: DemandeAcces, db: Annotated[Session, Depends(get_db)]
) -> ReponseDemande:
    agent = db.get(Agent, payload.agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    acces = db.get(AccesAlternatif, agent.id)
    if acces is None or not acces.actif:
        _refuser(db, agent)

    maintenant = datetime.now(UTC)
    demande = DemandeAccesAlterne(
        id=str(uuid4()),
        demandeur_id=agent.id,
        statut="EN_ATTENTE",
        motif=payload.motif,
        date_demande=maintenant,
        expire_a=maintenant + timedelta(seconds=_ttl_demande()),
        quota_utilisations=_quota(),
    )
    db.add(demande)
    db.commit()
    db.refresh(demande)
    journaliser(db, agent, "ACCES_ALTERNATIF_DEMANDE", demande.id)
    return ReponseDemande(
        demande_id=demande.id, statut=demande.statut, expire_a=demande.expire_a
    )


@router.post("/{demande_id}/valider", response_model=ReponseDecision)
def valider(
    demande_id: str,
    decision: DecisionDemande,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict, Depends(exiger_role(portees=(PORTEE_COMPLETE,)))
    ],
) -> ReponseDecision:
    """Le second agent est authentifié par biométrie (JWT F2, portée complète)."""

    validateur = db.get(Agent, claims["sub"])
    if validateur is None or validateur.statut != "ACTIF":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Validateur invalide"
        )

    demande = db.get(DemandeAccesAlterne, demande_id)
    if demande is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Demande introuvable"
        )
    if demande.demandeur_id == validateur.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auto-validation interdite",
        )
    if demande.statut != "EN_ATTENTE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Demande déjà traitée",
        )
    if en_utc(demande.expire_a) <= datetime.now(UTC):
        demande.statut = "EXPIREE"
        db.commit()
        journaliser(db, validateur, "ACCES_ALTERNATIF_REFUS", demande.id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Demande expirée"
        )

    demande.validateur_id = validateur.id
    demande.date_decision = datetime.now(UTC)
    demande.statut = (
        "APPROUVEE" if decision.decision == "APPROUVER" else "REFUSEE"
    )
    db.commit()
    journaliser(db, validateur, "ACCES_ALTERNATIF_VALIDATION", demande.id)
    return ReponseDecision(demande_id=demande.id, statut=demande.statut)


@router.post("/verifier", response_model=ReponseSession)
def verifier_session(
    agent_id: Annotated[str, Form()],
    demande_id: Annotated[str, Form()],
    nonce: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    mot_de_passe: Annotated[str, Form()],
    code_totp: Annotated[str, Form()],
    db: Annotated[Session, Depends(get_db)],
) -> ReponseSession:
    agent = db.get(Agent, agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    demande = db.get(DemandeAccesAlterne, demande_id)
    if demande is None or demande.demandeur_id != agent.id:
        _refuser(db, agent)
    if demande.statut != "APPROUVEE":
        _refuser(db, agent, demande.id)
    if en_utc(demande.expire_a) <= datetime.now(UTC):
        _refuser(db, agent, demande.id)
    if demande.utilisations >= demande.quota_utilisations:
        _refuser(db, agent, demande.id)

    acces = db.get(AccesAlternatif, agent.id)
    if acces is None or not acces.actif:
        _refuser(db, agent, demande.id)

    try:
        nonce_bytes = _decoder_base64url(nonce)
        signature_bytes = _decoder_base64url(signature)
    except Exception:
        _refuser(db, agent, demande.id)

    message = nonce_bytes
    if not verifier_signature(agent.cle_publique, message, signature_bytes):
        _refuser(db, agent, demande.id)
    if not verifier_mot_de_passe(acces.mot_de_passe_hash, mot_de_passe):
        _refuser(db, agent, demande.id)

    try:
        secret_totp = dechiffrer_secret(acces.totp_secret_chiffre, acces.iv).decode()
    except ErreurChiffrement:
        _refuser(db, agent, demande.id)
    if not verifier_code(secret_totp, code_totp):
        _refuser(db, agent, demande.id)

    if not consommer_defi(db, agent.id, nonce_bytes):
        journaliser(db, agent, "ACCES_ALTERNATIF_REFUS", demande.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
        )

    reinitialiser_echecs(db, agent)
    demande.utilisations += 1
    db.commit()

    duree = _duree_jeton()
    jeton = creer_jeton(
        agent,
        portee=PORTEE_CONSULTATION,
        duree_secondes=duree,
        claims_supplementaires={
            "demande_id": demande.id,
            "acces_alternatif": True,
        },
    )
    journaliser(db, agent, "ACCES_ALTERNATIF_OK", demande.id)
    return ReponseSession(
        jeton=jeton,
        expire_dans=duree,
        portee=PORTEE_CONSULTATION,
        role=agent.role.nom,
        pseudonyme=agent.pseudonyme,
    )
