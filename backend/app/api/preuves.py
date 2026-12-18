"""Routes F3/F4 d'Aya : dépôt et consultation intégrée des preuves."""

from datetime import datetime
from typing import Annotated
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE, PORTEE_CONSULTATION
from ..securite.limitation import limiter
from ..securite.rbac import exiger_role
from ..stockage.database import Agent, Preuve, get_db
from ..stockage.depot import consulter_preuve, deposer_preuve
from ..stockage.fichiers import FichierPreuveError
from ..stockage.journal_service import journaliser

router = APIRouter(prefix="/preuves", tags=["preuves"])


class RecuPreuve(BaseModel):
    id: str
    hash_sha256: str
    nom_fichier: str


class ResumePreuve(BaseModel):
    id: str
    hash_sha256: str
    nom_fichier: str
    statut: str
    date_depot: datetime


@router.get("", response_model=list[ResumePreuve])
def lister_preuves(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict,
        Depends(
            exiger_role(
                "DEPOSANT",
                "ENQUETEUR",
                portees=(PORTEE_COMPLETE, PORTEE_CONSULTATION),
            )
        ),
    ],
) -> list[ResumePreuve]:
    """Retourne les métadonnées nécessaires à la liste F4, jamais le contenu."""
    preuves = db.scalars(
        select(Preuve).order_by(Preuve.date_depot.desc(), Preuve.id)
    )
    return [
        ResumePreuve(
            id=preuve.id,
            hash_sha256=preuve.hash_sha256,
            nom_fichier=preuve.nom_fichier,
            statut=preuve.statut,
            date_depot=preuve.date_depot,
        )
        for preuve in preuves
    ]


@router.post(
    "",
    response_model=RecuPreuve,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limiter("preuves_depot", 60, 60))],
)
async def deposer(
    fichier: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict, Depends(exiger_role("DEPOSANT", portees=(PORTEE_COMPLETE,)))
    ],
) -> RecuPreuve:
    """F3 : chiffre un fichier, calcule son hash et renvoie le reçu."""

    try:
        preuve = await deposer_preuve(db, fichier, claims["sub"])
    except FichierPreuveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        agent = db.get(Agent, claims["sub"])
        journaliser(db, agent, "DEPOT_PREUVE", preuve.id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        Path(preuve.chemin_fichier_chiffre).unlink(missing_ok=True)
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc

    return RecuPreuve(
        id=preuve.id, hash_sha256=preuve.hash_sha256, nom_fichier=preuve.nom_fichier
    )


@router.get("/{preuve_id}")
def consulter(
    preuve_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict,
        Depends(
            exiger_role(
                "DEPOSANT",
                "ENQUETEUR",
                portees=(PORTEE_COMPLETE, PORTEE_CONSULTATION),
            )
        ),
    ],
) -> StreamingResponse:
    """F4 : vérifie l'intégrité avant de servir une preuve déchiffrée."""

    preuve = db.get(Preuve, preuve_id)
    if preuve is None:
        raise HTTPException(status_code=404, detail="Preuve introuvable")
    try:
        contenu = consulter_preuve(db, preuve, commit_on_integrity=False)
    except FichierPreuveError as exc:
        try:
            agent = db.get(Agent, claims["sub"])
            journaliser(db, agent, "ALERTE_INTEGRITE", preuve.id, commit=False)
            db.commit()
        except Exception as journal_exc:
            db.rollback()
            raise HTTPException(
                status_code=503, detail="Journalisation indisponible"
            ) from journal_exc
        raise HTTPException(status_code=409, detail="ALERTE_INTEGRITE") from exc
    agent = db.get(Agent, claims["sub"])
    try:
        journaliser(db, agent, "CONSULTATION", preuve.id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc
    nom_ascii = "preuve.bin"
    nom_encode = quote(preuve.nom_fichier, safe="")
    return StreamingResponse(
        iter([contenu]),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename=\"{nom_ascii}\"; filename*=UTF-8''{nom_encode}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
