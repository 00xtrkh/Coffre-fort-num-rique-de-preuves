import hashlib
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
)
from app.stockage.database import JournalAudit, Preuve, SessionLocal


def _jeton(role: str, portee: str = PORTEE_COMPLETE) -> str:
    agent = SimpleNamespace(
        id=str(uuid4()),
        pseudonyme=f"agent-{role.lower()}",
        role=SimpleNamespace(nom=role),
    )
    return creer_jeton(agent, portee=portee)


def _entetes(role: str, portee: str = PORTEE_COMPLETE) -> dict[str, str]:
    return {"Authorization": f"Bearer {_jeton(role, portee)}"}


def test_depot_chiffre_et_recu() -> None:
    """F3 : le reçu contient le hash du fichier original."""

    contenu = b"preuve de test"
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.txt", contenu, "text/plain")},
        )

    assert response.status_code == 201
    recu = response.json()
    assert recu["hash_sha256"] == hashlib.sha256(contenu).hexdigest()

    with SessionLocal() as db:
        preuve = db.get(Preuve, recu["id"])
        assert preuve is not None
        fichier_chiffre = Path(preuve.chemin_fichier_chiffre)
        assert fichier_chiffre.exists()
        assert fichier_chiffre.read_bytes() != contenu
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.ressource_id == recu["id"]
                )
            ).scalars()
        )
        assert actions == ["DEPOT_PREUVE"]


def test_depot_refuse_un_role_non_deposant() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("AUDITEUR"),
            files={"fichier": ("preuve.txt", b"contenu", "text/plain")},
        )

    assert response.status_code == 403


def test_depot_interdit_en_session_restreinte() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT", PORTEE_CONSULTATION),
            files={"fichier": ("preuve.txt", b"contenu", "text/plain")},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Portée insuffisante"


def test_consultation_verifie_integrite_et_bloque_une_alteration() -> None:
    contenu = b"preuve a consulter"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.txt", contenu, "text/plain")},
        )
        preuve_id = depot.json()["id"]
        consultation = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert consultation.status_code == 200
    assert consultation.content == contenu

    with SessionLocal() as db:
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.ressource_id == preuve_id
                )
            ).scalars()
        )
    assert actions == ["DEPOT_PREUVE", "CONSULTATION"]

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        contenu_chiffre = bytearray(chemin.read_bytes())
        contenu_chiffre[-1] ^= 1
        chemin.write_bytes(contenu_chiffre)

    with TestClient(app) as client:
        alerte = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert alerte.status_code == 409
    assert alerte.json()["detail"] == "ALERTE_INTEGRITE"

    with SessionLocal() as db:
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.ressource_id == preuve_id
                )
            ).scalars()
        )
    assert actions == ["DEPOT_PREUVE", "CONSULTATION", "ALERTE_INTEGRITE"]


def test_consultation_autorisee_en_session_restreinte() -> None:
    contenu = b"preuve consulte en session degradee"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.txt", contenu, "text/plain")},
        )
        preuve_id = depot.json()["id"]
        consultation = client.get(
            f"/preuves/{preuve_id}",
            headers=_entetes("ENQUETEUR", PORTEE_CONSULTATION),
        )

    assert consultation.status_code == 200
    assert consultation.content == contenu
