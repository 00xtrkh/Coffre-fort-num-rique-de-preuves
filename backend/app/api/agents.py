"""Opérations minimales de cycle de vie des agents, auditées transactionnellement."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE
from ..securite.rbac import exiger_role
from ..stockage.database import Agent, GabaritBiometrique, get_db
from ..stockage.journal_service import journaliser

router = APIRouter(prefix="/agents", tags=["cycle de vie des agents"])


class ReponseCycleVie(BaseModel):
    agent_id: str
    statut: str
    evenement: str


def _administrateur(db: Session, claims: dict) -> Agent:
    acteur = db.get(Agent, claims.get("sub"))
    if (
        acteur is None
        or acteur.statut != "ACTIF"
        or acteur.role is None
        or acteur.role.nom != "ADMINISTRATEUR"
        or claims.get("role") != "ADMINISTRATEUR"
    ):
        raise HTTPException(status_code=403, detail="Administrateur actif requis")
    return acteur


def _commit_avec_audit(db: Session, acteur: Agent, cible: Agent, action: str) -> None:
    try:
        journaliser(db, acteur, action, cible.id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Cycle de vie annulé : journalisation indisponible",
        ) from exc


@router.post("/{agent_id}/enrolement", response_model=ReponseCycleVie)
def activer_enrolement(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict, Depends(exiger_role("ADMINISTRATEUR", portees=(PORTEE_COMPLETE,)))
    ],
) -> ReponseCycleVie:
    acteur = _administrateur(db, claims)
    cible = db.get(Agent, agent_id)
    if cible is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    if cible.statut != "EN_ENROLEMENT":
        raise HTTPException(status_code=409, detail="L’agent n’est pas en attente d’enrôlement")
    modalites = set(
        db.scalars(
            select(GabaritBiometrique.modalite).where(
                GabaritBiometrique.agent_id == cible.id
            )
        )
    )
    if not {"VISAGE", "EMPREINTE"} <= modalites:
        raise HTTPException(status_code=409, detail="Les gabarits biométriques requis manquent")
    cible.statut = "ACTIF"
    _commit_avec_audit(db, acteur, cible, "ENROLEMENT")
    return ReponseCycleVie(agent_id=cible.id, statut=cible.statut, evenement="ENROLEMENT")


@router.post("/{agent_id}/suspension", response_model=ReponseCycleVie)
def suspendre(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict, Depends(exiger_role("ADMINISTRATEUR", portees=(PORTEE_COMPLETE,)))
    ],
) -> ReponseCycleVie:
    acteur = _administrateur(db, claims)
    cible = db.get(Agent, agent_id)
    if cible is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    if cible.statut != "ACTIF":
        raise HTTPException(status_code=409, detail="Seul un agent actif peut être suspendu")
    cible.statut = "SUSPENDU"
    _commit_avec_audit(db, acteur, cible, "SUSPENSION")
    return ReponseCycleVie(agent_id=cible.id, statut=cible.statut, evenement="SUSPENSION")


@router.post("/{agent_id}/revocation", response_model=ReponseCycleVie)
def revoquer(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict, Depends(exiger_role("ADMINISTRATEUR", portees=(PORTEE_COMPLETE,)))
    ],
) -> ReponseCycleVie:
    acteur = _administrateur(db, claims)
    cible = db.get(Agent, agent_id)
    if cible is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    if cible.statut not in ("ACTIF", "SUSPENDU", "EN_ENROLEMENT"):
        raise HTTPException(status_code=409, detail="L’agent ne peut plus être révoqué")
    cible.statut = "REVOQUE"
    _commit_avec_audit(db, acteur, cible, "REVOCATION")
    return ReponseCycleVie(agent_id=cible.id, statut=cible.statut, evenement="REVOCATION")
