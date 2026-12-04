from fastapi import FastAPI

from .api.health import router as health_router

app = FastAPI(
    title="Coffre-fort numérique de preuves",
    description="API du projet de protection et de traçabilité des preuves judiciaires numériques.",
    version="0.1.0",
)

app.include_router(health_router)
