import base64
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete, select, update

from app.biometrie.descripteurs import extraire_empreinte, extraire_visage, serialiser
from app.main import app
from app.securite.chiffrement import chiffrer_gabarit
from app.securite.jetons import decoder_jeton
from app.securite.signatures import message_a_signer
from app.stockage.database import (
    Agent,
    DefiNonce,
    GabaritBiometrique,
    JournalAudit,
    Role,
    SessionLocal,
    init_db,
)

ROLE_IDS = {"DEPOSANT": 1, "ENQUETEUR": 2, "ADMINISTRATEUR": 3, "AUDITEUR": 4}
TAILLE = (64, 64)


def _image(motif: str) -> bytes:
    image = Image.new("L", TAILLE)
    pixels = image.load()
    for x in range(TAILLE[0]):
        for y in range(TAILLE[1]):
            if motif == "vertical":
                actif = (x // 8) % 2 == 0
            elif motif == "horizontal":
                actif = (y // 8) % 2 == 0
            else:
                actif = ((x + y) // 8) % 2 == 0
            pixels[x, y] = 255 if actif else 0
    tampon = BytesIO()
    image.save(tampon, format="PNG")
    return tampon.getvalue()


def _role(db, nom: str) -> Role:
    role = db.execute(select(Role).where(Role.nom == nom)).scalar_one_or_none()
    if role is None:
        role = Role(id=ROLE_IDS[nom], nom=nom)
        db.add(role)
        db.commit()
    return role


def _seed_agent(
    db,
    statut: str = "ACTIF",
    visage: bytes | None = None,
    empreinte: bytes | None = None,
) -> tuple[Agent, Ed25519PrivateKey, bytes, bytes]:
    role = _role(db, "DEPOSANT")
    cle = Ed25519PrivateKey.generate()
    publique = cle.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    agent = Agent(
        id=str(uuid4()),
        pseudonyme=f"agent-{uuid4()}",
        role_id=role.id,
        statut=statut,
        cle_publique=publique,
    )
    db.add(agent)

    visage = visage or _image("vertical")
    empreinte = empreinte or _image("diagonal")
    for modalite, contenu, extraire in (
        ("VISAGE", visage, extraire_visage),
        ("EMPREINTE", empreinte, extraire_empreinte),
    ):
        chiffre, iv = chiffrer_gabarit(serialiser(extraire(contenu)))
        db.add(
            GabaritBiometrique(
                id=str(uuid4()),
                agent_id=agent.id,
                modalite=modalite,
                gabarit_chiffre=chiffre,
                iv=iv,
            )
        )
    db.commit()
    db.refresh(agent)
    return agent, cle, visage, empreinte


def _signer(
    cle: Ed25519PrivateKey, nonce: str, visage: bytes, empreinte: bytes
) -> str:
    message = message_a_signer(
        base64.urlsafe_b64decode(nonce.encode()), visage, empreinte
    )
    return base64.urlsafe_b64encode(cle.sign(message)).decode()


def _fichiers(visage: bytes, empreinte: bytes) -> dict:
    return {
        "visage": ("visage.png", visage, "image/png"),
        "empreinte": ("empreinte.png", empreinte, "image/png"),
    }


def _defi(client: TestClient, agent: Agent) -> dict:
    response = client.post("/auth/defi", json={"agent_id": agent.id})
    assert response.status_code == 200, response.text
    return response.json()


def _verifier(
    client: TestClient,
    agent: Agent,
    cle: Ed25519PrivateKey,
    defi: dict,
    visage: bytes,
    empreinte: bytes,
    signature: str | None = None,
):
    return client.post(
        "/auth/verifier",
        data={
            "agent_id": agent.id,
            "nonce": defi["nonce"],
            "signature": signature or _signer(cle, defi["nonce"], visage, empreinte),
        },
        files=_fichiers(visage, empreinte),
    )


def _actions(agent_id: str) -> list[str]:
    with SessionLocal() as db:
        return list(
            db.execute(
                select(JournalAudit.action).where(JournalAudit.agent_id == agent_id)
            ).scalars()
        )


def _echecs(agent_id: str) -> int:
    with SessionLocal() as db:
        return db.execute(
            select(Agent.echecs_consecutifs).where(Agent.id == agent_id)
        ).scalar_one()


@pytest.fixture(autouse=True)
def _base_propre():
    init_db()
    with SessionLocal() as db:
        for modele in (JournalAudit, DefiNonce, GabaritBiometrique, Agent):
            db.execute(delete(modele))
        db.commit()
    yield


def test_authentification_reussie_retourne_un_jeton_court() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 200, response.text
    corps = response.json()
    claims = decoder_jeton(corps["jeton"])
    assert claims["sub"] == agent.id
    assert claims["role"] == "DEPOSANT"
    assert claims["pseudonyme"] == agent.pseudonyme
    assert corps["type"] == "Bearer"
    assert corps["expire_dans"] > 0
    assert _actions(agent.id) == ["AUTH_OK"]


def test_rejeu_du_meme_nonce_refuse() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        premiere = _verifier(client, agent, cle, defi, visage, empreinte)
        rejeu = _verifier(client, agent, cle, defi, visage, empreinte)

    assert premiere.status_code == 200
    assert rejeu.status_code == 401
    assert rejeu.json()["detail"] == "Authentification refusée"
    assert _actions(agent.id) == ["AUTH_OK", "AUTH_REJEU"]


def test_nonce_expire_refuse() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        nonce = base64.urlsafe_b64decode(defi["nonce"].encode())
        with SessionLocal() as db:
            db.execute(
                update(DefiNonce)
                .where(DefiNonce.nonce == nonce)
                .values(expire_a=datetime.now(UTC) - timedelta(seconds=1))
            )
            db.commit()
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 401
    assert "AUTH_REJEU" in _actions(agent.id)


def test_signature_invalide_refusee() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    mauvaise_cle = Ed25519PrivateKey.generate()
    with TestClient(app) as client:
        defi = _defi(client, agent)
        signature = _signer(mauvaise_cle, defi["nonce"], visage, empreinte)
        response = _verifier(
            client, agent, cle, defi, visage, empreinte, signature=signature
        )

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)
    assert _echecs(agent.id) == 1


def test_signature_liee_aux_captures() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        signature = _signer(cle, defi["nonce"], visage, empreinte)
        response = _verifier(
            client,
            agent,
            cle,
            defi,
            _image("horizontal"),
            _image("vertical"),
            signature=signature,
        )

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)


def test_agent_suspendu_refuse() -> None:
    with SessionLocal() as db:
        agent, _, _, _ = _seed_agent(db, statut="SUSPENDU")

    with TestClient(app) as client:
        response = client.post("/auth/defi", json={"agent_id": agent.id})

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)


def test_score_sous_le_seuil_refuse() -> None:
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(
            client, agent, cle, defi, _image("horizontal"), _image("vertical")
        )

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)
    assert _echecs(agent.id) == 1


def test_verrouillage_apres_n_echecs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_MAX_ECHECS", "3")
    monkeypatch.setenv("AUTH_DUREE_VERROU", "600")

    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db)

    mauvaise_cle = Ed25519PrivateKey.generate()
    with TestClient(app) as client:
        for _ in range(3):
            defi = _defi(client, agent)
            signature = _signer(mauvaise_cle, defi["nonce"], visage, empreinte)
            refus = _verifier(
                client, agent, cle, defi, visage, empreinte, signature=signature
            )
            assert refus.status_code == 401

        bloque = client.post("/auth/defi", json={"agent_id": agent.id})

    assert bloque.status_code == 401
    with SessionLocal() as db:
        verrou = db.execute(
            select(Agent.verrouille_jusqua).where(Agent.id == agent.id)
        ).scalar_one()
    assert verrou is not None


def test_capture_invalide_ne_compte_pas_comme_echec() -> None:
    with SessionLocal() as db:
        agent, cle, _, _ = _seed_agent(db)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = client.post(
            "/auth/verifier",
            data={
                "agent_id": agent.id,
                "nonce": defi["nonce"],
                "signature": _signer(
                    cle, defi["nonce"], b"pas une image", b"pas une image"
                ),
            },
            files=_fichiers(b"pas une image", b"pas une image"),
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "Capture invalide"
    assert _echecs(agent.id) == 0
