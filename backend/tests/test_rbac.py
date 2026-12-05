from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
    decoder_jeton,
)


def _jeton(role: str, portee: str = PORTEE_COMPLETE) -> str:
    agent = SimpleNamespace(
        id=str(uuid4()),
        pseudonyme=f"agent-{role.lower()}",
        role=SimpleNamespace(nom=role),
    )
    return creer_jeton(agent, portee=portee)


def test_jeton_contient_role_et_portee() -> None:
    claims = decoder_jeton(_jeton("ENQUETEUR", PORTEE_CONSULTATION))
    assert claims["role"] == "ENQUETEUR"
    assert claims["portee"] == PORTEE_CONSULTATION


def test_absence_de_jeton_refusee() -> None:
    with TestClient(app) as client:
        response = client.get("/preuves/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 401


def test_jeton_invalide_refuse() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/preuves/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": "Bearer pas-un-jeton"},
        )

    assert response.status_code == 401


def test_role_insuffisant_refuse() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers={"Authorization": f"Bearer {_jeton('ENQUETEUR')}"},
            files={"fichier": ("preuve.txt", b"contenu", "text/plain")},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Rôle insuffisant"
