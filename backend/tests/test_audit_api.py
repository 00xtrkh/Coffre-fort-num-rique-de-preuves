from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.main import app
from app.securite.jetons import PORTEE_CONSULTATION, creer_jeton
from app.stockage.database import (
    Agent,
    JournalAudit,
    Role,
    SessionLocal,
    _installer_protections_journal,
    engine,
)
from app.stockage.journal_db import DepotJournalSQL
from app.stockage.journal import EvenementJournal


def _entetes(role: str, portee: str | None = None) -> dict[str, str]:
    with SessionLocal() as db:
        role_db = db.execute(select(Role).where(Role.nom == role)).scalar_one()
        agent = Agent(
            id=str(uuid4()), pseudonyme=f"audit-{uuid4().hex[:12]}",
            role_id=role_db.id, statut="ACTIF", cle_publique=b"p" * 32,
        )
        agent.role = role_db
        db.add(agent)
        db.flush()
        token = creer_jeton(agent, **({"portee": portee} if portee else {}))
        db.commit()
    return {"Authorization": f"Bearer {token}"}


def test_verification_journal_est_reservee_aux_auditeurs() -> None:
    with TestClient(app) as client:
        refuse = client.get("/audit/verification", headers=_entetes("ENQUETEUR"))
        portee_limitee = client.get(
            "/audit/verification",
            headers=_entetes("AUDITEUR", PORTEE_CONSULTATION),
        )
        autorise = client.get("/audit/verification", headers=_entetes("AUDITEUR"))

    assert refuse.status_code == 403
    assert portee_limitee.status_code == 403
    assert autorise.status_code == 200
    assert set(autorise.json()) == {
        "valide",
        "entrees_verifiees",
        "position_erreur",
        "type_anomalie",
        "erreur",
        "dernier_hash_valide",
        "dernier_ancrage",
    }
    assert set(autorise.json()["dernier_ancrage"]) == {
        "etat",
        "present",
        "nombre",
        "sequence",
        "identifiant_entree",
        "hash_tete",
        "horodatage",
        "position_erreur",
        "erreur",
    }


def test_verification_signale_une_signature_corrompue() -> None:
    ligne_id = None
    signature_valide = None
    try:
        with TestClient(app) as client:
            with engine.begin() as connexion:
                connexion.exec_driver_sql(
                    "DROP TRIGGER IF EXISTS journal_audit_refuser_update"
                )
            with SessionLocal() as db:
                DepotJournalSQL(db).ajouter(
                    EvenementJournal(None, "EXPORT", "preuve-test", datetime.now(UTC))
                )
                ligne = db.execute(
                    select(JournalAudit).order_by(JournalAudit.id.desc()).limit(1)
                ).scalar_one()
                signature_valide = ligne.signature
                ligne_id = ligne.id
                ligne.signature = b""
                db.commit()
            response = client.get(
                "/audit/verification", headers=_entetes("ADMINISTRATEUR")
            )

        assert response.status_code == 200
        assert response.json()["valide"] is False
        assert response.json()["erreur"] == "La signature Ed25519 est absente."
    finally:
        if ligne_id is not None and signature_valide is not None:
            with SessionLocal() as db:
                ligne = db.get(JournalAudit, ligne_id)
                if ligne is not None:
                    ligne.signature = signature_valide
                    db.commit()
        _installer_protections_journal()
