"""API F5 de demande, validation et exécution d'opérations sur les preuves."""

from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE
from ..securite.limitation import limiter
from ..securite.rbac import exiger_role
from ..stockage.database import Agent, DossierAgent, DemandeValidation, Preuve, get_db
from ..stockage.dossier_service import exiger_membre_dossier
from ..stockage.operations_preuves import (
    ROLES_DEMANDE,
    ROLES_DECISION,
    ROLES_OPERATION,
    ROLES_CONSULTATION_GLOBALE,
    agent_autorise,
    creer_demande,
    demande_visible,
    demandes_visibles,
    executer_export,
    executer_transfert,
    valider_demande,
    vue_demande,
)

router = APIRouter(prefix="/operations-preuves", tags=["transfert et export F5"])
_SESSION_COMPLETE = (PORTEE_COMPLETE,)


class EntreeStricte(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemandeTransfert(EntreeStricte):
    preuve_id: str = Field(min_length=1, max_length=36)
    destinataire_id: str = Field(min_length=1, max_length=36)
    motif: str = Field(min_length=1, max_length=500)

    @field_validator("motif")
    @classmethod
    def motif_non_vide(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("Le motif ne peut pas être vide")
        return valeur


class DemandeExport(EntreeStricte):
    preuve_id: str = Field(min_length=1, max_length=36)
    motif: str = Field(min_length=1, max_length=500)

    @field_validator("motif")
    @classmethod
    def motif_non_vide(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("Le motif ne peut pas être vide")
        return valeur


class MotifRefus(EntreeStricte):
    motif_refus: str = Field(min_length=1, max_length=500)

    @field_validator("motif_refus")
    @classmethod
    def motif_non_vide(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("Le motif du refus ne peut pas être vide")
        return valeur


class ReponseDemande(BaseModel):
    id: str
    preuve_id: str
    nom_fichier: str | None
    type_demande: str
    statut: str
    demandeur_id: str
    demandeur: str | None
    destinataire_id: str | None
    destinataire: str | None
    validateur_id: str | None
    validateur: str | None
    motif: str | None
    motif_refus: str | None
    motif_echec: str | None
    date_demande: datetime
    date_approbation: datetime | None
    date_execution: datetime | None
    expire_a: datetime | None


def _acteur(db: Session, claims: dict, roles: tuple[str, ...]) -> Agent:
    return agent_autorise(db, claims, roles)


@router.get("/tableau-de-bord")
def tableau_de_bord(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE, portees=_SESSION_COMPLETE))],
) -> dict[str, int]:
    acteur = _acteur(db, claims, (*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE))
    requete = select(DemandeValidation.statut, func.count()).group_by(DemandeValidation.statut)
    if acteur.role.nom not in ROLES_CONSULTATION_GLOBALE:
        requete = requete.where(
            or_(
                DemandeValidation.demandeur_id == acteur.id,
                DemandeValidation.destinataire_id == acteur.id,
                DemandeValidation.validateur_id == acteur.id,
            )
        )
    totaux = {statut: nombre for statut, nombre in db.execute(requete)}
    return {
        "en_attente": totaux.get("EN_ATTENTE", 0),
        "approuvees": totaux.get("APPROUVEE", 0),
        "executees": totaux.get("EXECUTEE", 0),
        "refusees_expirees_echecs": sum(totaux.get(s, 0) for s in ("REFUSEE", "EXPIREE", "ECHEC")),
        "total": sum(totaux.values()),
    }


@router.get("/preuves")
def preuves_detenu(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, portees=_SESSION_COMPLETE))],
) -> list[dict]:
    acteur = _acteur(db, claims, ROLES_OPERATION)
    preuves = db.scalars(
        select(Preuve)
        .join(DossierAgent, DossierAgent.dossier_id == Preuve.dossier_id)
        .where(
            Preuve.detenteur_actuel == acteur.id,
            Preuve.statut == "INTEGRE",
            DossierAgent.agent_id == acteur.id,
        )
        .order_by(Preuve.date_depot.desc())
    )
    return [
        {"id": p.id, "dossier_id": p.dossier_id, "nom_fichier": p.nom_fichier, "hash_sha256": p.hash_sha256, "date_depot": p.date_depot}
        for p in preuves
    ]


@router.get("/destinataires")
def destinataires(
    dossier_id: Annotated[str, Query(min_length=36, max_length=36)],
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, portees=_SESSION_COMPLETE))],
) -> list[dict[str, str]]:
    acteur = _acteur(db, claims, ROLES_OPERATION)
    exiger_membre_dossier(db, dossier_id, acteur.id)
    agents = db.scalars(
        select(Agent)
        .join(DossierAgent, DossierAgent.agent_id == Agent.id)
        .where(
            Agent.id != acteur.id,
            Agent.statut == "ACTIF",
            DossierAgent.dossier_id == dossier_id,
        )
        .order_by(Agent.pseudonyme)
    )
    return [
        {"id": agent.id, "pseudonyme": agent.pseudonyme, "role": agent.role.nom}
        for agent in agents
        if agent.role is not None
        and agent.role.nom in ROLES_OPERATION
        and (agent.date_fin_habilitation is None or agent.date_fin_habilitation >= datetime.now().date())
    ]


@router.post(
    "/transferts",
    response_model=ReponseDemande,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limiter("operations_demandes", 30, 60))],
)
def demander_transfert(
    entree: DemandeTransfert,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_DEMANDE, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, ROLES_DEMANDE)
    demande = creer_demande(
        db,
        acteur,
        preuve_id=entree.preuve_id,
        type_demande="TRANSFERT",
        motif=entree.motif,
        destinataire_id=entree.destinataire_id,
    )
    return vue_demande(db, demande)


@router.post(
    "/exports",
    response_model=ReponseDemande,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limiter("operations_demandes", 30, 60))],
)
def demander_export(
    entree: DemandeExport,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_DEMANDE, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, ROLES_DEMANDE)
    demande = creer_demande(
        db,
        acteur,
        preuve_id=entree.preuve_id,
        type_demande="EXPORT",
        motif=entree.motif,
    )
    return vue_demande(db, demande)


@router.get("/demandes", response_model=list[ReponseDemande])
def historique(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE, portees=_SESSION_COMPLETE))],
) -> list[dict]:
    acteur = _acteur(db, claims, (*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE))
    return [vue_demande(db, demande) for demande in demandes_visibles(db, acteur)]


@router.get("/demandes/en-attente", response_model=list[ReponseDemande])
def demandes_en_attente(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_CONSULTATION_GLOBALE, *ROLES_DECISION, portees=_SESSION_COMPLETE))],
) -> list[dict]:
    acteur = _acteur(db, claims, (*ROLES_CONSULTATION_GLOBALE, *ROLES_DECISION))
    requete = select(DemandeValidation).where(
        DemandeValidation.statut == "EN_ATTENTE"
    )
    if acteur.role.nom not in ROLES_CONSULTATION_GLOBALE:
        requete = (
            requete.join(Preuve, Preuve.id == DemandeValidation.preuve_id)
            .join(DossierAgent, DossierAgent.dossier_id == Preuve.dossier_id)
            .where(DossierAgent.agent_id == acteur.id)
        )
    demandes = db.scalars(requete.order_by(DemandeValidation.date_demande))
    return [vue_demande(db, demande) for demande in demandes]


@router.get("/demandes/{demande_id}", response_model=ReponseDemande)
def detail_demande(
    demande_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, (*ROLES_OPERATION, *ROLES_CONSULTATION_GLOBALE))
    return vue_demande(db, demande_visible(db, acteur, demande_id))


@router.post(
    "/demandes/{demande_id}/approbation",
    response_model=ReponseDemande,
    dependencies=[Depends(limiter("operations_decisions", 60, 60))],
)
def approuver(
    demande_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_DECISION, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, ROLES_DECISION)
    return vue_demande(db, valider_demande(db, acteur, demande_id, approuver=True))


@router.post(
    "/demandes/{demande_id}/refus",
    response_model=ReponseDemande,
    dependencies=[Depends(limiter("operations_decisions", 60, 60))],
)
def refuser(
    demande_id: str,
    entree: MotifRefus,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_DECISION, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, ROLES_DECISION)
    return vue_demande(
        db,
        valider_demande(db, acteur, demande_id, approuver=False, motif_refus=entree.motif_refus),
    )


@router.post(
    "/demandes/{demande_id}/executer-transfert",
    response_model=ReponseDemande,
    dependencies=[Depends(limiter("operations_executions", 30, 60))],
)
def executer_transfert_route(
    demande_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, portees=_SESSION_COMPLETE))],
) -> dict:
    acteur = _acteur(db, claims, ROLES_OPERATION)
    return vue_demande(db, executer_transfert(db, acteur, demande_id))


@router.post(
    "/demandes/{demande_id}/executer-export",
    dependencies=[Depends(limiter("operations_executions", 30, 60))],
)
def executer_export_route(
    demande_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(exiger_role(*ROLES_OPERATION, portees=_SESSION_COMPLETE))],
) -> Response:
    acteur = _acteur(db, claims, ROLES_OPERATION)
    contenu, nom = executer_export(db, acteur, demande_id)
    nom_ascii = "export-preuve.zip"
    return StreamingResponse(
        iter([contenu]),
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=\"{nom_ascii}\"; filename*=UTF-8''{quote(nom)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
