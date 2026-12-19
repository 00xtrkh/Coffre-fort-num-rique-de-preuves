import base64
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from app.main import app
from app.securite.jetons import PORTEE_CONSULTATION, creer_jeton
from app.stockage.database import (
    Agent,
    GabaritBiometrique,
    JournalAudit,
    Role,
    SessionLocal,
    init_db,
)
from app.stockage.journal_service import journaliser as journaliser_reel


def _agent(db, role_name: str, statut: str) -> Agent:
    role = db.execute(select(Role).where(Role.nom == role_name)).scalar_one()
    agent = Agent(
        id=str(uuid4()),
        pseudonyme=f"test-{uuid4().hex[:12]}",
        role_id=role.id,
        statut=statut,
        cle_publique=os.urandom(32),
    )
    db.add(agent)
    db.flush()
    return agent


def _admin_token() -> tuple[str, str]:
    init_db()
    with SessionLocal() as db:
        admin = _agent(db, "ADMINISTRATEUR", "ACTIF")
        token = creer_jeton(admin)
        db.commit()
        return admin.id, token


def test_routes_agents_et_audit_sont_enregistrees_une_fois() -> None:
    routes = app.openapi()["paths"]
    attendues = (
        ("/agents", "GET"),
        ("/agents", "POST"),
        ("/agents/{agent_id}/suspension", "POST"),
        ("/agents/{agent_id}/revocation", "POST"),
        ("/audit/verification", "GET"),
    )
    for chemin, methode in attendues:
        assert methode.lower() in routes[chemin]
    assert "/agents/{agent_id}/enrolement" not in routes


def test_suspension_et_revocation_sont_auditees() -> None:
    admin_id, token = _admin_token()
    with SessionLocal() as db:
        cible_suspension = _agent(db, "DEPOSANT", "ACTIF")
        cible_revocation = _agent(db, "DEPOSANT", "SUSPENDU")
        ids = (cible_suspension.id, cible_revocation.id)
        db.commit()

    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        responses = [
            client.post(f"/agents/{ids[0]}/suspension", headers=headers),
            client.post(f"/agents/{ids[1]}/revocation", headers=headers),
        ]

    assert [response.status_code for response in responses] == [200, 200]
    assert [response.json()["statut"] for response in responses] == ["SUSPENDU", "REVOQUE"]
    with SessionLocal() as db:
        evenements = list(
            db.execute(
                select(JournalAudit.action, JournalAudit.ressource_id).where(
                    JournalAudit.agent_id == admin_id,
                    JournalAudit.ressource_id.in_(ids),
                )
            )
        )
    assert len(evenements) == 2
    assert set(evenements) == {
        ("SUSPENSION", ids[0]),
        ("REVOCATION", ids[1]),
    }


def test_cycle_vie_refuse_non_admin_et_session_degradee() -> None:
    admin_id, _admin_claim = _admin_token()
    with SessionLocal() as db:
        admin = db.get(Agent, admin_id)
        jeton_degrade = creer_jeton(admin, portee=PORTEE_CONSULTATION)
        enqueteur = _agent(db, "ENQUETEUR", "ACTIF")
        jeton_enqueteur = creer_jeton(enqueteur)
        cible_suspension = _agent(db, "DEPOSANT", "ACTIF")
        cible_revocation = _agent(db, "DEPOSANT", "ACTIF")
        ids = (cible_suspension.id, cible_revocation.id)
        db.commit()

    with TestClient(app) as client:
        reponses = [
            client.post(
                f"/agents/{ids[0]}/suspension",
                headers={"Authorization": f"Bearer {jeton_enqueteur}"},
            ),
            client.post(
                f"/agents/{ids[0]}/suspension",
                headers={"Authorization": f"Bearer {jeton_degrade}"},
            ),
            client.post(
                f"/agents/{ids[1]}/revocation",
                headers={"Authorization": f"Bearer {jeton_enqueteur}"},
            ),
            client.post(
                f"/agents/{ids[1]}/revocation",
                headers={"Authorization": f"Bearer {jeton_degrade}"},
            ),
        ]

    assert [reponse.status_code for reponse in reponses] == [403, 403, 403, 403]
    with SessionLocal() as db:
        assert [db.get(Agent, identifiant).statut for identifiant in ids] == ["ACTIF", "ACTIF"]
        assert db.scalar(
            select(func.count())
            .select_from(JournalAudit)
            .where(JournalAudit.ressource_id.in_(ids))
        ) == 0


@pytest.mark.parametrize("action", ["suspension", "revocation"])
def test_echec_audit_annule_la_transition_agent(monkeypatch, action: str) -> None:
    _admin_id, token = _admin_token()
    with SessionLocal() as db:
        cible = _agent(db, "DEPOSANT", "ACTIF")
        cible_id = cible.id
        db.commit()

    def echec(*args, **kwargs):
        raise RuntimeError("signature indisponible")

    monkeypatch.setattr("app.api.agents.journaliser", echec)
    with TestClient(app) as client:
        response = client.post(
            f"/agents/{cible_id}/{action}",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 503
    with SessionLocal() as db:
        assert db.get(Agent, cible_id).statut == "ACTIF"


def _preparer_enrolement_f1(monkeypatch) -> None:
    async def lire_captures(_fichiers, _nom):
        return [b"capture-traitee"]

    monkeypatch.setattr("app.api.agents._lire_captures", lire_captures)
    monkeypatch.setattr("app.api.agents._creer_gabarit", lambda *_args: b"gabarit")
    monkeypatch.setattr(
        "app.api.agents.chiffrer_gabarit",
        lambda _gabarit, _agent_id, _modalite: (b"gabarit-chiffre", os.urandom(12)),
    )


def _demander_enrolement_f1(client: TestClient, token: str, pseudonyme: str):
    cle_publique = base64.urlsafe_b64encode(os.urandom(32)).decode()
    fichiers = [
        ("visages", ("visage.jpg", b"image", "image/jpeg")),
        ("empreintes", ("empreinte.png", b"image/png")),
    ]
    return client.post(
        "/agents",
        headers={"Authorization": f"Bearer {token}"},
        data={"pseudonyme": pseudonyme, "role": "ENQUETEUR", "cle_publique": cle_publique},
        files=fichiers,
    )


def test_enrolement_f1_journalise_une_seule_fois(monkeypatch) -> None:
    _preparer_enrolement_f1(monkeypatch)
    _admin_id, token = _admin_token()
    assert "/agents/{agent_id}/enrolement" not in app.openapi()["paths"]

    with TestClient(app) as client:
        response = _demander_enrolement_f1(client, token, f"f1-{uuid4().hex[:10]}")

    assert response.status_code == 201, response.text
    agent_id = response.json()["id"]
    with SessionLocal() as db:
        assert db.get(Agent, agent_id).statut == "EN_ENROLEMENT"
        nombre_evenements = db.scalar(
            select(func.count())
            .select_from(JournalAudit)
            .where(
                JournalAudit.action == "ENROLEMENT",
                JournalAudit.ressource_id == agent_id,
            )
        )
    assert nombre_evenements == 1


def test_echec_journal_f1_annule_creation_agent(monkeypatch) -> None:
    _preparer_enrolement_f1(monkeypatch)
    _admin_id, token = _admin_token()
    pseudonyme = f"f1-echec-{uuid4().hex[:8]}"

    def echec_apres_insertion(*args, **kwargs):
        journaliser_reel(*args, **kwargs)
        raise RuntimeError("signature indisponible")

    monkeypatch.setattr("app.api.agents.journaliser", echec_apres_insertion)
    with SessionLocal() as db:
        gabarits_avant = db.scalar(select(func.count()).select_from(GabaritBiometrique))
        evenements_avant = db.scalar(select(func.count()).select_from(JournalAudit))
    with TestClient(app, raise_server_exceptions=False) as client:
        response = _demander_enrolement_f1(client, token, pseudonyme)

    assert response.status_code == 500
    with SessionLocal() as db:
        assert db.scalar(select(Agent).where(Agent.pseudonyme == pseudonyme)) is None
        assert db.scalar(select(func.count()).select_from(GabaritBiometrique)) == gabarits_avant
        assert db.scalar(select(func.count()).select_from(JournalAudit)) == evenements_avant
