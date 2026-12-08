from fastapi import FastAPI

from .api.agents import router as agents_router
from .api.auth import router as auth_router
from .api.auth_alternatif import router as auth_alternatif_router
from .api.health import router as health_router
from .api.operations_preuves import router as operations_preuves_router
from .api.preuves import router as preuves_router
from .stockage.database import init_db


app = FastAPI(
    title="Coffre-fort numérique de preuves",
    description="API du projet de protection et de traçabilité des preuves judiciaires numériques.",
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(agents_router)
app.include_router(auth_alternatif_router)
app.include_router(preuves_router)
app.include_router(operations_preuves_router)


@app.on_event("startup")
def startup() -> None:
    # Socle SQL d'Aya : les migrations complètes pourront être ajoutées ensuite.
    init_db()
