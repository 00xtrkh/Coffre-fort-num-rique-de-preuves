"""Contrôles communs d'appartenance aux dossiers."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .database import Dossier, DossierAgent


def est_membre_dossier(db: Session, dossier_id: str | None, agent_id: str) -> bool:
    if dossier_id is None:
        return False
    return db.get(DossierAgent, (dossier_id, agent_id)) is not None


def exiger_membre_dossier(db: Session, dossier_id: str | None, agent_id: str) -> Dossier:
    if dossier_id is None:
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    dossier = db.get(Dossier, dossier_id)
    if dossier is None or dossier.statut != "ACTIF" or not est_membre_dossier(db, dossier_id, agent_id):
        # Même réponse pour dossier absent et dossier non visible : ne pas révéler son existence.
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    return dossier
