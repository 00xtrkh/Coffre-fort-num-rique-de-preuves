"""Routes F3/F4 d'Aya : dépôt et consultation intégrée des preuves."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..stockage.database import Preuve, get_db
from ..stockage.depot import consulter_preuve, deposer_preuve
from ..stockage.fichiers import FichierPreuveError

router = APIRouter(prefix="/preuves", tags=["preuves"])


class RecuPreuve(BaseModel):
    id: str
    hash_sha256: str
    nom_fichier: str


def role_temporaire(x_role: Annotated[str | None, Header()] = None) -> str:
    """Point d'intégration F2 : Tarik remplacera ce header par le JWT/RBAC."""

    # Tâche F3/F4 : les rôles autorisés viennent du cahier des charges.
    # Dépendance Tarik (F2) : ce header n'est pas une authentification réelle.
    return x_role or ""


@router.post("", response_model=RecuPreuve, status_code=status.HTTP_201_CREATED)
async def deposer(
    fichier: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
    role: Annotated[str, Depends(role_temporaire)],
) -> RecuPreuve:
    """F3 : chiffre un fichier, calcule son hash et renvoie le reçu."""

    if role != "DEPOSANT":
        raise HTTPException(status_code=403, detail="Rôle insuffisant")
    # F2 fournira plus tard l'identifiant réel de l'agent dans le JWT.
    agent_id = "agent-temporaire"
    try:
        preuve = await deposer_preuve(db, fichier, agent_id)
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
    role: Annotated[str, Depends(role_temporaire)],
) -> StreamingResponse:
    """F4 : vérifie l'intégrité avant de servir une preuve déchiffrée."""

    if role not in {"DEPOSANT", "ENQUETEUR"}:
        raise HTTPException(status_code=403, detail="Rôle insuffisant")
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
