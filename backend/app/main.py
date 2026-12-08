from fastapi import FastAPI

from .api.agents import router as agents_router
from .api.auth import router as auth_router
from .api.auth_alternatif import router as auth_alternatif_router
from .api.agents import router as agents_router
from .api.audit import router as audit_router
from .api.health import router as health_router
from .api.operations_preuves import router as operations_preuves_router
from .api.preuves import router as preuves_router
from .securite.signatures import valider_configuration_signature_journal
from .stockage.ancrage import valider_configuration_ancrage
from .stockage.database import init_db
from .stockage.journal_db import charger_cles_publiques_journal


app = FastAPI(
    title="Coffre-fort numérique de preuves",
    description="API du projet de protection et de traçabilité des preuves judiciaires numériques.",
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(agents_router)
app.include_router(auth_router)
app.include_router(agents_router)
app.include_router(auth_alternatif_router)
app.include_router(audit_router)
app.include_router(preuves_router)
app.include_router(operations_preuves_router)


@app.on_event("startup")
def startup() -> None:
    valider_configuration_signature_journal()
    charger_cles_publiques_journal()
    valider_configuration_ancrage()
    init_db()
