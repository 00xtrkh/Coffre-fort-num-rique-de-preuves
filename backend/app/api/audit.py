"""Consultation réservée de l'état de vérification du journal."""

from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE
from ..securite.rbac import exiger_role
from ..stockage.database import Agent, get_db
from ..stockage.ancrage import AncrageFichier
from ..stockage.audit_service import verifier_audit_complet
from ..stockage.journal_service import journaliser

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


@router.get("/verification", response_model=ReponseVerification)
def verifier(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict,
        Depends(exiger_role("ADMINISTRATEUR", "AUDITEUR", portees=(PORTEE_COMPLETE,))),
    ],
) -> ReponseVerification:
    """Vérifie chaîne et ancrages, puis journalise la vérification terminée.

    L'événement AUDIT_VERIFICATION est volontairement écrit après le contrôle.
    Il n'altère donc pas le résultat courant et sera inclus dans la vérification
    suivante.
    """
    agent = db.get(Agent, claims.get("sub"))
    if (
        agent is None
        or agent.statut != "ACTIF"
        or agent.role is None
        or agent.role.nom not in ("ADMINISTRATEUR", "AUDITEUR")
        or claims.get("role") != agent.role.nom
        or (
            agent.date_fin_habilitation is not None
            and agent.date_fin_habilitation < date.today()
        )
    ):
        raise HTTPException(status_code=403, detail="Agent auditeur inactif ou non autorisé")
    try:
        resultat = verifier_audit_complet(db, AncrageFichier())
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Vérification indisponible") from exc
    try:
        journaliser(
            db,
            agent,
            "AUDIT_VERIFICATION",
            "VALIDE" if resultat.valide else "INVALIDE",
            commit=False,
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation de la vérification indisponible"
        ) from exc
    return ReponseVerification(
        valide=resultat.valide,
        entrees_verifiees=resultat.entrees_verifiees,
        position_erreur=resultat.position_erreur,
        type_anomalie=resultat.type_anomalie,
        erreur=resultat.erreur,
        dernier_hash_valide=resultat.dernier_hash_valide,
        dernier_ancrage=ReponseAncrage(**asdict(resultat.ancrage)),
    )
