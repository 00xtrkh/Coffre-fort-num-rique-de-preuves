"""Routes F3/F4 d'Aya : dépôt et consultation intégrée des preuves."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..securite.jetons import PORTEE_COMPLETE, PORTEE_CONSULTATION
from ..securite.rbac import exiger_role
from ..stockage.database import Preuve, get_db
from ..stockage.depot import consulter_preuve, deposer_preuve
from ..stockage.fichiers import FichierPreuveError

router = APIRouter(prefix="/preuves", tags=["preuves"])


class RecuPreuve(BaseModel):
    id: str
    hash_sha256: str
    nom_fichier: str


@router.post("", response_model=RecuPreuve, status_code=status.HTTP_201_CREATED)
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

    # F6 (Ayoub) : écrire DEPOT_PREUVE dans le journal chaîné.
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
        contenu = consulter_preuve(db, preuve)
    except FichierPreuveError as exc:
        # F6 (Ayoub) : écrire ALERTE_INTEGRITE dans le journal chaîné.
        raise HTTPException(status_code=409, detail="ALERTE_INTEGRITE") from exc
    return StreamingResponse(
        iter([contenu]),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{preuve.nom_fichier}"'},
    )
