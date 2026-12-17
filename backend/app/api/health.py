from fastapi import APIRouter

from ..biometrie.anti_usurpation import est_active

router = APIRouter()


@router.get("/health", summary="Vérifier que l’API répond")
def health() -> dict[str, object]:
    reponse: dict[str, object] = {"status": "ok"}
    if not est_active():
        reponse["avertissement"] = (
            "Détection du vivant désactivée (FACE_LIVENESS_ENABLED=false)."
        )
    return reponse
