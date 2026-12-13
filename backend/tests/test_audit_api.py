import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.securite.jetons import PORTEE_CONSULTATION, creer_jeton, decoder_jeton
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
            role_id=role_db.id, statut="ACTIF", cle_publique=os.urandom(32),
        )
        agent.role = role_db
        db.add(agent)
        db.flush()
        token = creer_jeton(agent, **({"portee": portee} if portee else {}))
        db.commit()
    return {"Authorization": f"Bearer {token}"}


def test_verification_journal_est_reservee_aux_auditeurs() -> None:
    with TestClient(app) as client:
        headers_interdit = _entetes("ENQUETEUR")
        headers_portee_limitee = _entetes("AUDITEUR", PORTEE_CONSULTATION)
        headers_auditeur = _entetes("AUDITEUR")
        agent_id = decoder_jeton(
            headers_auditeur["Authorization"].removeprefix("Bearer ")
        )["sub"]
        with SessionLocal() as db:
            DepotJournalSQL(db).ajouter(
                EvenementJournal(
                    UUID(agent_id),
                    "AUDIT_VERIFICATION",
                    "VALIDE",
                    datetime.now(UTC),
                )
            )
        avant = _instantane_journal()

        refuse = client.get("/audit/verification", headers=headers_interdit)
        portee_limitee = client.get(
            "/audit/verification", headers=headers_portee_limitee
        )
        autorise = client.get("/audit/verification", headers=headers_auditeur)
        apres = _instantane_journal()

    assert refuse.status_code == 403
    assert portee_limitee.status_code == 403
    assert autorise.status_code == 200
    assert autorise.json()["entrees_verifiees"] == len(avant)
    assert autorise.json()["dernier_hash_valide"] == avant[-1][6]
    assert apres == avant
    assert sum(ligne[2] == "AUDIT_VERIFICATION" for ligne in apres) == sum(
        ligne[2] == "AUDIT_VERIFICATION" for ligne in avant
    )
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


def test_consultation_entrees_est_authentifiee_et_reservee_aux_auditeurs() -> None:
    with TestClient(app) as client:
        sans_jeton = client.get("/audit/entrees")
        role_interdit = client.get(
            "/audit/entrees", headers=_entetes("ENQUETEUR")
        )
        portee_limitee = client.get(
            "/audit/entrees",
            headers=_entetes("AUDITEUR", PORTEE_CONSULTATION),
        )
        auditeur = client.get("/audit/entrees", headers=_entetes("AUDITEUR"))
        administrateur = client.get(
            "/audit/entrees", headers=_entetes("ADMINISTRATEUR")
        )

    assert sans_jeton.status_code == 401
    assert role_interdit.status_code == 403
    assert portee_limitee.status_code == 403
    assert auditeur.status_code == 200
    assert administrateur.status_code == 200
    assert set(auditeur.json()) == {"entrees", "total", "limit", "offset"}


def _instantane_journal() -> list[tuple]:
    with SessionLocal() as db:
        lignes = db.scalars(select(JournalAudit).order_by(JournalAudit.id)).all()
        return [
            (
                ligne.id,
                ligne.agent_id,
                ligne.action,
                ligne.ressource_id,
                ligne.horodatage,
                ligne.hash_precedent,
                ligne.hash_entree,
                ligne.signature,
                ligne.format_version,
                ligne.signature_key_id,
            )
            for ligne in lignes
        ]


def test_consultation_retourne_les_entrees_reelles_ordonnee_et_paginee_sans_mutation() -> None:
    horodatages = [
        datetime(2026, 1, 1, 12, minute, tzinfo=UTC) for minute in (1, 2, 3)
    ]
    with TestClient(app) as client:
        headers = _entetes("AUDITEUR")
        agent_id = decoder_jeton(headers["Authorization"].removeprefix("Bearer "))["sub"]
        avant = _instantane_journal()
        ressources = [f"preuve-audit-{uuid4()}-{index}" for index in range(1, 4)]
        for ressource_id, horodatage in zip(ressources, horodatages, strict=True):
            with SessionLocal() as db:
                DepotJournalSQL(db).ajouter(
                    EvenementJournal(
                        UUID(agent_id),
                        "DEPOT_PREUVE",
                        ressource_id,
                        horodatage,
                    )
                )
        instantane = _instantane_journal()
        debut = len(avant)

        premiere_page = client.get(
            "/audit/entrees", params={"limit": 2, "offset": debut}, headers=headers
        )
        seconde_page = client.get(
            "/audit/entrees", params={"limit": 2, "offset": debut + 2}, headers=headers
        )

    assert premiere_page.status_code == 200
    assert seconde_page.status_code == 200
    page_1 = premiere_page.json()
    page_2 = seconde_page.json()
    lignes = page_1["entrees"] + page_2["entrees"]
    assert [ligne["action"] for ligne in lignes] == ["DEPOT_PREUVE"] * 3
    assert [ligne["id"] for ligne in lignes] == sorted(ligne["id"] for ligne in lignes)
    timestamps_recus = [datetime.fromisoformat(ligne["horodatage"]) for ligne in lignes]
    assert [
        valeur.replace(tzinfo=UTC) if valeur.tzinfo is None else valeur.astimezone(UTC)
        for valeur in timestamps_recus
    ] == horodatages
    assert page_1["total"] == len(instantane)
    assert page_1["limit"] == 2 and page_1["offset"] == debut
    assert page_2["offset"] == debut + 2
    assert [ligne["ressource_id"] for ligne in lignes] == ressources
    for ligne in lignes:
        assert set(ligne) == {"id", "horodatage", "action", "agent_id", "ressource_id"}
        assert ligne["agent_id"] == agent_id
        assert not {"hash_precedent", "hash_entree", "signature", "signature_key_id"} & set(ligne)

    assert _instantane_journal() == instantane
    with SessionLocal() as db:
        from app.stockage.journal_db import verifier_journal_sql

        assert verifier_journal_sql(db).valide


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
            avant_verification = _instantane_journal()
            response = client.get(
                "/audit/verification", headers=_entetes("ADMINISTRATEUR")
            )
            apres_verification = _instantane_journal()

        assert response.status_code == 200
        assert response.json()["valide"] is False
        assert response.json()["erreur"] == "La signature Ed25519 est absente."
        assert apres_verification == avant_verification
    finally:
        if ligne_id is not None and signature_valide is not None:
            with SessionLocal() as db:
                ligne = db.get(JournalAudit, ligne_id)
                if ligne is not None:
                    ligne.signature = signature_valide
                    db.commit()
        _installer_protections_journal()
