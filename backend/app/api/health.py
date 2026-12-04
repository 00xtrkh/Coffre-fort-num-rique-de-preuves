from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Vérifier que l’API répond")
def health() -> dict[str, str]:
    return {"status": "ok"}
