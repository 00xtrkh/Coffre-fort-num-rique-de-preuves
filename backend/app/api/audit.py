"""Consultation réservée de l'état de vérification du journal."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE
from ..securite.rbac import exiger_role
from ..stockage.database import JournalAudit, get_db
from ..stockage.ancrage import AncrageFichier
from ..stockage.audit_service import verifier_audit_complet

router = APIRouter(prefix="/audit", tags=["audit"])


class ReponseAncrage(BaseModel):
    etat: str
    present: bool
    nombre: int
    sequence: int | None
    identifiant_entree: int | None
    hash_tete: str | None
    horodatage: datetime | None
    position_erreur: int | None
    erreur: str | None


class ReponseVerification(BaseModel):
    valide: bool
    entrees_verifiees: int
    position_erreur: int | None
    type_anomalie: str | None
    erreur: str | None
    dernier_hash_valide: str
    dernier_ancrage: ReponseAncrage


class ReponseEntreeAudit(BaseModel):
    id: int
    horodatage: datetime
    action: str
    agent_id: str | None
    ressource_id: str | None


class ReponsePageAudit(BaseModel):
    entrees: list[ReponseEntreeAudit]
    total: int
    limit: int
    offset: int


@router.get("/entrees", response_model=ReponsePageAudit)
def consulter_entrees(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict,
        Depends(exiger_role("ADMINISTRATEUR", "AUDITEUR", portees=(PORTEE_COMPLETE,))),
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReponsePageAudit:
    """Retourne une page en lecture seule avec les champs nécessaires à l'audit.

    Les hashes, signatures, identifiants de clé et données de preuve ne sont
    pas exposés par cette route.
    """
    total = db.scalar(select(func.count()).select_from(JournalAudit)) or 0
    lignes = db.execute(
        select(
            JournalAudit.id,
            JournalAudit.horodatage,
            JournalAudit.action,
            JournalAudit.agent_id,
            JournalAudit.ressource_id,
        )
        .order_by(JournalAudit.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()
    return ReponsePageAudit(
        entrees=[
            ReponseEntreeAudit(
                id=id_entree,
                horodatage=horodatage,
                action=action,
                agent_id=agent_id,
                ressource_id=ressource_id,
            )
            for id_entree, horodatage, action, agent_id, ressource_id in lignes
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/verification", response_model=ReponseVerification)
def verifier(
    db: Annotated[Session, Depends(get_db)],
    _claims: Annotated[
        dict,
        Depends(exiger_role("ADMINISTRATEUR", "AUDITEUR", portees=(PORTEE_COMPLETE,))),
    ],
) -> ReponseVerification:
    """Vérifie la chaîne et les ancrages sans écrire dans le journal."""
    try:
        resultat = verifier_audit_complet(db, AncrageFichier())
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Vérification indisponible") from exc
    return ReponseVerification(
        valide=resultat.valide,
        entrees_verifiees=resultat.entrees_verifiees,
        position_erreur=resultat.position_erreur,
        type_anomalie=resultat.type_anomalie,
        erreur=resultat.erreur,
        dernier_hash_valide=resultat.dernier_hash_valide,
        dernier_ancrage=ReponseAncrage(**asdict(resultat.ancrage)),
    )
