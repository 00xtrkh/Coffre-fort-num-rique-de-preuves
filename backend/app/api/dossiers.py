"""Gestion administrative des dossiers et de leurs membres autorisés."""

from datetime import datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE, PORTEE_CONSULTATION
from ..securite.rbac import exiger_role
from ..stockage.database import Agent, Dossier, DossierAgent, Preuve, get_db
from ..stockage.dossier_service import exiger_membre_dossier
from ..stockage.journal_service import journaliser
from ..stockage.operations_preuves import agent_autorise

router = APIRouter(prefix="/dossiers", tags=["dossiers"])
_ADMIN = exiger_role("ADMINISTRATEUR", portees=(PORTEE_COMPLETE,))
_LECTEUR = exiger_role("ADMINISTRATEUR", "DEPOSANT", "ENQUETEUR", portees=(PORTEE_COMPLETE, PORTEE_CONSULTATION))
_ROLES_OPERATIONNELS = {"DEPOSANT", "ENQUETEUR"}


class EntreeStricte(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreationDossier(EntreeStricte):
    reference: str = Field(min_length=2, max_length=80)
    intitule: str = Field(min_length=2, max_length=160)

    @field_validator("reference", "intitule")
    @classmethod
    def texte_non_vide(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("La valeur ne peut pas être vide")
        return valeur


class AffectationAgent(EntreeStricte):
    agent_id: str = Field(min_length=36, max_length=36)


class AffectationPreuve(EntreeStricte):
    dossier_id: str = Field(min_length=36, max_length=36)


class ReponseDossier(BaseModel):
    id: str
    reference: str
    intitule: str
    statut: str
    cree_le: datetime


class ReponseMembre(BaseModel):
    id: str
    pseudonyme: str
    role: str


class ReponsePreuveNonAffectee(BaseModel):
    id: str
    nom_fichier: str
    depose_par: str
    detenteur_actuel: str
    date_depot: datetime


def _membre(db: Session, dossier_id: str, agent_id: str) -> bool:
    return db.get(DossierAgent, (dossier_id, agent_id)) is not None


def _reponse(dossier: Dossier) -> ReponseDossier:
    return ReponseDossier(
        id=dossier.id,
        reference=dossier.reference,
        intitule=dossier.intitule,
        statut=dossier.statut,
        cree_le=dossier.cree_le,
    )


def _commit_audit(db: Session, acteur: Agent, action: str, ressource: str) -> None:
    try:
        journaliser(db, acteur, action, ressource, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Journalisation indisponible") from exc


@router.get("", response_model=list[ReponseDossier])
def lister_dossiers(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_LECTEUR)],
) -> list[ReponseDossier]:
    acteur = agent_autorise(db, claims, ("ADMINISTRATEUR", "DEPOSANT", "ENQUETEUR"))
    if acteur.role.nom == "ADMINISTRATEUR":
        dossiers = db.scalars(select(Dossier).order_by(Dossier.reference)).all()
    else:
        dossiers = db.scalars(
            select(Dossier)
            .join(DossierAgent, DossierAgent.dossier_id == Dossier.id)
            .where(DossierAgent.agent_id == acteur.id, Dossier.statut == "ACTIF")
            .order_by(Dossier.reference)
        ).all()
    return [_reponse(d) for d in dossiers]


@router.post("", response_model=ReponseDossier, status_code=status.HTTP_201_CREATED)
def creer_dossier(
    entree: CreationDossier,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_ADMIN)],
) -> ReponseDossier:
    administrateur = agent_autorise(db, claims, ("ADMINISTRATEUR",))
    if db.scalar(select(Dossier).where(Dossier.reference == entree.reference)) is not None:
        raise HTTPException(status_code=409, detail="Référence de dossier déjà utilisée")
    dossier = Dossier(
        id=str(uuid4()),
        reference=entree.reference,
        intitule=entree.intitule,
        statut="ACTIF",
        cree_par=administrateur.id,
    )
    db.add(dossier)
    db.flush()
    _commit_audit(db, administrateur, "DOSSIER_CREATION", dossier.id)
    db.refresh(dossier)
    return _reponse(dossier)


@router.get("/{dossier_id}/membres", response_model=list[ReponseMembre])
def lister_membres(
    dossier_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_LECTEUR)],
) -> list[ReponseMembre]:
    acteur = agent_autorise(db, claims, ("ADMINISTRATEUR", "DEPOSANT", "ENQUETEUR"))
    if acteur.role.nom != "ADMINISTRATEUR":
        exiger_membre_dossier(db, dossier_id, acteur.id)
    membres = db.scalars(
        select(Agent)
        .join(DossierAgent, DossierAgent.agent_id == Agent.id)
        .where(DossierAgent.dossier_id == dossier_id)
        .order_by(Agent.pseudonyme)
    ).all()
    return [ReponseMembre(id=a.id, pseudonyme=a.pseudonyme, role=a.role.nom) for a in membres]


@router.post("/{dossier_id}/membres", status_code=status.HTTP_204_NO_CONTENT)
def affecter_membre(
    dossier_id: str,
    entree: AffectationAgent,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_ADMIN)],
) -> None:
    administrateur = agent_autorise(db, claims, ("ADMINISTRATEUR",))
    dossier = db.get(Dossier, dossier_id)
    agent = db.get(Agent, entree.agent_id)
    if dossier is None or dossier.statut != "ACTIF":
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    if (
        agent is None
        or agent.statut != "ACTIF"
        or agent.role is None
        or agent.role.nom not in _ROLES_OPERATIONNELS
    ):
        raise HTTPException(status_code=422, detail="L’agent doit être actif et avoir un rôle opérationnel")
    if _membre(db, dossier_id, agent.id):
        raise HTTPException(status_code=409, detail="Agent déjà affecté au dossier")
    db.add(DossierAgent(dossier_id=dossier_id, agent_id=agent.id, affecte_par=administrateur.id))
    _commit_audit(db, administrateur, "DOSSIER_AFFECTATION", dossier_id)


@router.delete("/{dossier_id}/membres/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def retirer_membre(
    dossier_id: str,
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_ADMIN)],
) -> None:
    administrateur = agent_autorise(db, claims, ("ADMINISTRATEUR",))
    affectation = db.get(DossierAgent, (dossier_id, agent_id))
    if affectation is None:
        raise HTTPException(status_code=404, detail="Affectation introuvable")
    preuves_detenu = db.scalar(
        select(Preuve.id).where(
            Preuve.dossier_id == dossier_id,
            Preuve.detenteur_actuel == agent_id,
            Preuve.statut == "INTEGRE",
        ).limit(1)
    )
    if preuves_detenu:
        raise HTTPException(status_code=409, detail="Réaffecter d’abord les preuves détenues par cet agent")
    db.delete(affectation)
    _commit_audit(db, administrateur, "DOSSIER_DESAFFECTATION", dossier_id)


@router.get("/non-affectees/preuves", response_model=list[ReponsePreuveNonAffectee])
def lister_preuves_non_affectees(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_ADMIN)],
) -> list[ReponsePreuveNonAffectee]:
    agent_autorise(db, claims, ("ADMINISTRATEUR",))
    preuves = db.scalars(
        select(Preuve).where(Preuve.dossier_id.is_(None)).order_by(Preuve.date_depot)
    ).all()
    return [
        ReponsePreuveNonAffectee(
            id=p.id,
            nom_fichier=p.nom_fichier,
            depose_par=p.depose_par,
            detenteur_actuel=p.detenteur_actuel,
            date_depot=p.date_depot,
        )
        for p in preuves
    ]


@router.post("/preuves/{preuve_id}/affectation", status_code=status.HTTP_204_NO_CONTENT)
def affecter_preuve_historique(
    preuve_id: str,
    entree: AffectationPreuve,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_ADMIN)],
) -> None:
    administrateur = agent_autorise(db, claims, ("ADMINISTRATEUR",))
    preuve = db.get(Preuve, preuve_id)
    if preuve is None:
        raise HTTPException(status_code=404, detail="Preuve introuvable")
    if preuve.dossier_id is not None:
        raise HTTPException(status_code=409, detail="La preuve est déjà affectée à un dossier")
    dossier = db.get(Dossier, entree.dossier_id)
    if dossier is None or dossier.statut != "ACTIF":
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    # This is an explicit administrative classification of historical data;
    # all current dossier members gain access, even if the old holder is inactive.
    preuve.dossier_id = dossier.id
    _commit_audit(db, administrateur, "PREUVE_AFFECTATION_DOSSIER", preuve.id)
