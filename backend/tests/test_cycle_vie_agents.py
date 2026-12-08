from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.securite.jetons import creer_jeton
from app.stockage.database import (
    Agent,
    GabaritBiometrique,
    JournalAudit,
    Role,
    SessionLocal,
    init_db,
)


def _agent(db, role_name: str, statut: str) -> Agent:
    role = db.execute(select(Role).where(Role.nom == role_name)).scalar_one()
    agent = Agent(
        id=str(uuid4()),
        pseudonyme=f"test-{uuid4().hex[:12]}",
        role_id=role.id,
        statut=statut,
        cle_publique=b"p" * 32,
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


def test_cycle_vie_enrolement_suspension_et_revocation_sont_audites() -> None:
    admin_id, token = _admin_token()
    with SessionLocal() as db:
        cible_enrolement = _agent(db, "DEPOSANT", "EN_ENROLEMENT")
        for modalite in ("VISAGE", "EMPREINTE"):
            db.add(
                GabaritBiometrique(
                    id=str(uuid4()),
                    agent_id=cible_enrolement.id,
                    modalite=modalite,
                    gabarit_chiffre=b"gabarit-chiffre",
                    iv=b"i" * 12,
                )
            )
        cible_suspension = _agent(db, "DEPOSANT", "ACTIF")
        cible_revocation = _agent(db, "DEPOSANT", "SUSPENDU")
        ids = (cible_enrolement.id, cible_suspension.id, cible_revocation.id)
        db.commit()

    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        responses = [
            client.post(f"/agents/{ids[0]}/enrolement", headers=headers),
            client.post(f"/agents/{ids[1]}/suspension", headers=headers),
            client.post(f"/agents/{ids[2]}/revocation", headers=headers),
        ]

    assert [response.status_code for response in responses] == [200, 200, 200]
    assert [response.json()["statut"] for response in responses] == [
        "ACTIF", "SUSPENDU", "REVOQUE"
    ]
    with SessionLocal() as db:
        evenements = list(
            db.execute(
                select(JournalAudit.action, JournalAudit.ressource_id).where(
                    JournalAudit.agent_id == admin_id,
                    JournalAudit.ressource_id.in_(ids),
                )
            )
        )
    assert set(evenements) == {
        ("ENROLEMENT", ids[0]),
        ("SUSPENSION", ids[1]),
        ("REVOCATION", ids[2]),
    }


def test_echec_audit_annule_la_transition_agent(monkeypatch) -> None:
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
            f"/agents/{cible_id}/suspension",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 503
    with SessionLocal() as db:
        assert db.get(Agent, cible_id).statut == "ACTIF"
