import base64
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pyotp
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.main import app
from app.securite.chiffrement import chiffrer_secret
from app.securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
    decoder_jeton,
)
from app.securite.mot_de_passe import hacher
from app.stockage.database import (
    AccesAlternatif,
    Agent,
    DefiNonce,
    DemandeAccesAlterne,
    GabaritBiometrique,
    JournalAudit,
    Role,
    SessionLocal,
    init_db,
)

ROLE_IDS = {"DEPOSANT": 1, "ENQUETEUR": 2, "ADMINISTRATEUR": 3, "AUDITEUR": 4}
MOT_DE_PASSE = "mot-de-passe-demo"


def _role(db, nom: str) -> Role:
    role = db.execute(select(Role).where(Role.nom == nom)).scalar_one_or_none()
    if role is None:
        role = Role(id=ROLE_IDS[nom], nom=nom)
        db.add(role)
        db.commit()
    return role


def _creer_agent(
    db, role_nom: str = "DEPOSANT", avec_acces: bool = True
) -> tuple[SimpleNamespace, Ed25519PrivateKey, str | None]:
    role = _role(db, role_nom)
    cle = Ed25519PrivateKey.generate()
    publique = cle.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    agent = Agent(
        id=str(uuid4()),
        pseudonyme=f"agent-{uuid4()}",
        role_id=role.id,
        statut="ACTIF",
        cle_publique=publique,
    )
    db.add(agent)
    db.flush()
    agent_id = agent.id
    pseudonyme = agent.pseudonyme

    secret = None
    if avec_acces:
        secret = pyotp.random_base32()
        chiffre, iv = chiffrer_secret(secret.encode())
        db.add(
            AccesAlternatif(
                agent_id=agent_id,
                mot_de_passe_hash=hacher(MOT_DE_PASSE),
                totp_secret_chiffre=chiffre,
                iv=iv,
                actif=True,
            )
        )
    db.commit()
    return SimpleNamespace(id=agent_id, pseudonyme=pseudonyme), cle, secret


def _jeton(agent: Agent, role_nom: str, portee: str = PORTEE_COMPLETE) -> str:
    return creer_jeton(
        SimpleNamespace(
            id=agent.id,
            pseudonyme=agent.pseudonyme,
            role=SimpleNamespace(nom=role_nom),
        ),
        portee=portee,
    )


def _entetes(jeton: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {jeton}"}


def _demande(client: TestClient, agent: Agent) -> dict:
    response = client.post(
        "/auth/alternatif/demande",
        json={"agent_id": agent.id, "motif": "capteur hors service"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _valider(
    client: TestClient, jeton_validateur: str, demande_id: str, decision: str = "APPROUVER"
):
    return client.post(
        f"/auth/alternatif/{demande_id}/valider",
        headers=_entetes(jeton_validateur),
        json={"decision": decision},
    )


def _defi(client: TestClient, agent: Agent) -> str:
    response = client.post("/auth/defi", json={"agent_id": agent.id})
    assert response.status_code == 200, response.text
    return response.json()["nonce"]


def _signer(cle: Ed25519PrivateKey, nonce: str) -> str:
    message = base64.urlsafe_b64decode(nonce.encode())
    return base64.urlsafe_b64encode(cle.sign(message)).decode()


def _verifier(
    client: TestClient,
    agent: Agent,
    demande_id: str,
    cle: Ed25519PrivateKey,
    nonce: str,
    *,
    mot_de_passe: str = MOT_DE_PASSE,
    code_totp: str,
    signature: str | None = None,
):
    return client.post(
        "/auth/alternatif/verifier",
        data={
            "agent_id": agent.id,
            "demande_id": demande_id,
            "nonce": nonce,
            "signature": signature or _signer(cle, nonce),
            "mot_de_passe": mot_de_passe,
            "code_totp": code_totp,
        },
    )


def _actions(agent_id: str) -> list[str]:
    with SessionLocal() as db:
        return list(
            db.execute(
                select(JournalAudit.action).where(JournalAudit.agent_id == agent_id)
            ).scalars()
        )


@pytest.fixture(autouse=True)
def _base_propre():
    init_db()
    with SessionLocal() as db:
        for modele in (
            JournalAudit,
            DemandeAccesAlterne,
            AccesAlternatif,
            DefiNonce,
            GabaritBiometrique,
            Agent,
        ):
            db.execute(delete(modele))
        db.commit()
    yield


def test_parcours_alterne_complet() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    jeton_validateur = _jeton(validateur, "ENQUETEUR")
    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        validation = _valider(client, jeton_validateur, demande["demande_id"])
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert validation.status_code == 200
    assert validation.json()["statut"] == "APPROUVEE"
    assert response.status_code == 200, response.text
    corps = response.json()
    assert corps["portee"] == PORTEE_CONSULTATION
    claims = decoder_jeton(corps["jeton"])
    assert claims["portee"] == PORTEE_CONSULTATION
    assert claims["demande_id"] == demande["demande_id"]
    assert claims["sub"] == demandeur.id
    assert _actions(demandeur.id) == [
        "ACCES_ALTERNATIF_DEMANDE",
        "ACCES_ALTERNATIF_OK",
    ]


def test_sans_validation_refusee() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert response.status_code == 401
    assert "ACCES_ALTERNATIF_REFUS" in _actions(demandeur.id)


def test_mauvais_totp_refuse() -> None:
    with SessionLocal() as db:
        demandeur, cle, _ = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        nonce = _defi(client, demandeur)
        faux_code = pyotp.TOTP(pyotp.random_base32()).now()
        response = _verifier(
            client, demandeur, demande["demande_id"], cle, nonce, code_totp=faux_code
        )

    assert response.status_code == 401
    assert "ACCES_ALTERNATIF_REFUS" in _actions(demandeur.id)


def test_mauvais_mot_de_passe_refuse() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            mot_de_passe="mauvais",
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert response.status_code == 401


def test_auto_validation_interdite() -> None:
    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        response = _valider(
            client, _jeton(demandeur, "DEPOSANT"), demande["demande_id"]
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Auto-validation interdite"


def test_demande_expiree_refusee() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        with SessionLocal() as db:
            db.execute(
                update(DemandeAccesAlterne)
                .where(DemandeAccesAlterne.id == demande["demande_id"])
                .values(expire_a=datetime.now(UTC) - timedelta(seconds=1))
            )
            db.commit()
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert response.status_code == 401


def test_quota_epuise_refuse() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        with SessionLocal() as db:
            db.execute(
                update(DemandeAccesAlterne)
                .where(DemandeAccesAlterne.id == demande["demande_id"])
                .values(utilisations=1, quota_utilisations=1)
            )
            db.commit()
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert response.status_code == 401


def test_signature_invalide_refusee() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    mauvaise_cle = Ed25519PrivateKey.generate()
    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        nonce = _defi(client, demandeur)
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
            signature=_signer(mauvaise_cle, nonce),
        )

    assert response.status_code == 401


def test_session_restreinte_ne_peut_pas_deposer() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        nonce = _defi(client, demandeur)
        session = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )
        assert session.status_code == 200
        depot = client.post(
            "/preuves",
            headers=_entetes(session.json()["jeton"]),
            files={"fichier": ("preuve.txt", b"contenu", "text/plain")},
        )

    assert depot.status_code == 403
    assert depot.json()["detail"] == "Portée insuffisante"
