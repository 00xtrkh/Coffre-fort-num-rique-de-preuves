"""Tests F7 : suspension, réactivation et révocation d'un agent (Nissrin)."""

import base64
import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.securite.chiffrement import chiffrer_gabarit
from app.securite.jetons import creer_jeton
from app.securite.signatures import message_a_signer
from app.stockage.database import (
    AccesAlternatif,
    Agent,
    GabaritBiometrique,
    JournalAudit,
    Preuve,
    Role,
    SessionLocal,
    init_db,
)

FIXTURES = Path(__file__).parent / "fixtures"
VISAGE = FIXTURES / "visage_a1.jpg"
EMPREINTE = FIXTURES / "empreinte_reelle.png"
besoin_modele = pytest.mark.skipif(
    importlib.util.find_spec("insightface") is None,
    reason="InsightFace (modèle ArcFace) non installé",
)


# ------------------------------------------------------------------ outils
def _creer_agent(role_nom: str, statut: str = "ACTIF") -> Agent:
    """Agent en base avec des gabarits factices chiffrés et un accès F8."""
    init_db()
    with SessionLocal() as db:
        agent = Agent(
            id=str(uuid4()),
            pseudonyme=f"{role_nom.lower()}-{uuid4().hex[:8]}",
            role_id=db.scalar(select(Role.id).where(Role.nom == role_nom)),
            statut=statut,
            cle_publique=Ed25519PrivateKey.generate().public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            ),
        )
        db.add(agent)
        db.flush()
        for modalite in ("VISAGE", "EMPREINTE"):
            chiffre, iv = chiffrer_gabarit(b"gabarit-factice", agent.id, modalite)
            db.add(
                GabaritBiometrique(
                    id=str(uuid4()), agent_id=agent.id, modalite=modalite,
                    gabarit_chiffre=chiffre, iv=iv,
                )
            )
        db.add(
            AccesAlternatif(
                agent_id=agent.id, mot_de_passe_hash="x", totp_secret_chiffre=b"x", iv=b"x", actif=True
            )
        )
        db.commit()
        db.refresh(agent)
        agent.role
        db.expunge(agent)
        return agent


def _entete(agent: Agent) -> dict:
    return {"Authorization": f"Bearer {creer_jeton(agent)}"}


def _nb_gabarits(agent_id: str) -> int:
    with SessionLocal() as db:
        return db.scalar(
            select(func.count()).select_from(GabaritBiometrique).where(
                GabaritBiometrique.agent_id == agent_id
            )
        )


def _statut(agent_id: str) -> str:
    with SessionLocal() as db:
        return db.get(Agent, agent_id).statut


def _journal(action: str, ressource_id: str) -> JournalAudit | None:
    with SessionLocal() as db:
        return db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == action, JournalAudit.ressource_id == ressource_id
            )
        )


def _route_protegee(client: TestClient, agent: Agent) -> int:
    """Une route F4 quelconque : 404 si la session est acceptée, 403 sinon."""
    return client.get(f"/preuves/{uuid4()}", headers=_entete(agent)).status_code


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def admin() -> Agent:
    return _creer_agent("ADMINISTRATEUR")


# ------------------------------------------------------------------ contrôle d'accès
@pytest.mark.parametrize("action", ["suspension", "reactivation", "revocation"])
def test_routes_f7_reservees_administrateur(client, action):
    cible = _creer_agent("ENQUETEUR")
    assert client.post(f"/agents/{cible.id}/{action}").status_code == 401
    enqueteur = _creer_agent("ENQUETEUR")
    reponse = client.post(f"/agents/{cible.id}/{action}", headers=_entete(enqueteur))
    assert reponse.status_code == 403
    assert _statut(cible.id) == "ACTIF"


def test_agent_introuvable_404(client, admin):
    assert client.post(f"/agents/{uuid4()}/revocation", headers=_entete(admin)).status_code == 404


def test_administrateur_ne_peut_pas_se_revoquer_lui_meme(client, admin):
    reponse = client.post(f"/agents/{admin.id}/revocation", headers=_entete(admin))
    assert reponse.status_code == 400
    assert _statut(admin.id) == "ACTIF"


# ------------------------------------------------------------------ suspension
def test_suspension_bloque_les_sessions_puis_reactivation(client, admin):
    agent = _creer_agent("ENQUETEUR")
    assert _route_protegee(client, agent) == 404  # session acceptée

    reponse = client.post(f"/agents/{agent.id}/suspension", headers=_entete(admin))
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "SUSPENDU"
    assert _route_protegee(client, agent) == 403  # ancien jeton refusé tout de suite
    assert client.post("/auth/defi", json={"agent_id": agent.id}).status_code == 401
    assert _nb_gabarits(agent.id) == 2  # suspension temporaire : gabarits conservés
    assert _journal("SUSPENSION", agent.id) is not None

    # Une suspension ne se répète pas.
    assert client.post(f"/agents/{agent.id}/suspension", headers=_entete(admin)).status_code == 409

    reponse = client.post(f"/agents/{agent.id}/reactivation", headers=_entete(admin))
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "ACTIF"
    assert _journal("REACTIVATION", agent.id) is not None
    assert client.post("/auth/defi", json={"agent_id": agent.id}).status_code == 200


# ------------------------------------------------------------------ révocation
def test_revocation_complete(client, admin):
    agent = _creer_agent("DEPOSANT")
    with SessionLocal() as db:
        preuve_id = str(uuid4())
        db.add(
            Preuve(
                id=preuve_id, nom_fichier="p.txt", depose_par=agent.id, detenteur_actuel=agent.id,
                hash_sha256="0" * 64, chemin_fichier_chiffre=f"/tmp/{preuve_id}.bin",
                cle_enveloppee=b"k", iv=b"i", iv_cle=b"j",
            )
        )
        db.commit()
    assert _route_protegee(client, agent) == 404

    reponse = client.post(f"/agents/{agent.id}/revocation", headers=_entete(admin))
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["statut"] == "REVOQUE"
    assert corps["preuves_a_reaffecter"] == [preuve_id]

    # Ancien jeton refusé, nouvelle authentification impossible.
    assert _route_protegee(client, agent) == 403
    assert client.post("/auth/defi", json={"agent_id": agent.id}).status_code == 401
    # Gabarits supprimés, accès alternatif F8 désactivé.
    assert _nb_gabarits(agent.id) == 0
    with SessionLocal() as db:
        assert db.get(AccesAlternatif, agent.id).actif is False
        # Pseudonyme conservé pour l'historique.
        assert db.get(Agent, agent.id).pseudonyme == agent.pseudonyme
    # Journal : REVOCATION par l'administrateur, sur l'agent révoqué.
    entree = _journal("REVOCATION", agent.id)
    assert entree is not None and entree.agent_id == admin.id


def test_revocation_definitive(client, admin):
    agent = _creer_agent("ENQUETEUR")
    assert client.post(f"/agents/{agent.id}/revocation", headers=_entete(admin)).status_code == 200
    assert client.post(f"/agents/{agent.id}/revocation", headers=_entete(admin)).status_code == 409
    assert client.post(f"/agents/{agent.id}/reactivation", headers=_entete(admin)).status_code == 409
    assert client.post(f"/agents/{agent.id}/suspension", headers=_entete(admin)).status_code == 409
    assert _statut(agent.id) == "REVOQUE"


def test_agent_suspendu_peut_etre_revoque(client, admin):
    agent = _creer_agent("ENQUETEUR", statut="SUSPENDU")
    assert client.post(f"/agents/{agent.id}/revocation", headers=_entete(admin)).status_code == 200
    assert _statut(agent.id) == "REVOQUE"


# ------------------------------------------------------------------ parcours complet
@besoin_modele
def test_e2e_agent_connecte_puis_revoque(client, admin):
    """E2E F7 : enrôlement F1 → connexion F2 → révocation → requête suivante rejetée."""
    privee = Ed25519PrivateKey.generate()
    publique = base64.urlsafe_b64encode(
        privee.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    ).decode()
    visage, empreinte = VISAGE.read_bytes(), EMPREINTE.read_bytes()

    enrolement = client.post(
        "/agents",
        headers=_entete(admin),
        data={"pseudonyme": f"e2e-{uuid4().hex[:6]}", "role": "ENQUETEUR", "cle_publique": publique},
        files=[
            ("visages", ("v.jpg", visage, "image/jpeg")),
            ("empreintes", ("e.png", empreinte, "image/png")),
        ],
    )
    assert enrolement.status_code == 201, enrolement.text
    agent_id = enrolement.json()["id"]

    def connexion():
        defi = client.post("/auth/defi", json={"agent_id": agent_id})
        if defi.status_code != 200:
            return defi
        nonce = defi.json()["nonce"]
        signature = base64.urlsafe_b64encode(
            privee.sign(message_a_signer(base64.urlsafe_b64decode(nonce.encode()), visage, empreinte))
        ).decode()
        return client.post(
            "/auth/verifier",
            data={"agent_id": agent_id, "nonce": nonce, "signature": signature},
            files={"visage": ("v.jpg", visage, "image/jpeg"), "empreinte": ("e.png", empreinte, "image/png")},
        )

    session = connexion()
    assert session.status_code == 200, session.text
    jeton = {"Authorization": f"Bearer {session.json()['jeton']}"}
    assert client.get(f"/preuves/{uuid4()}", headers=jeton).status_code == 404  # session OK

    assert client.post(f"/agents/{agent_id}/revocation", headers=_entete(admin)).status_code == 200

    assert client.get(f"/preuves/{uuid4()}", headers=jeton).status_code == 403  # requête suivante rejetée
    assert connexion().status_code == 401  # plus aucune authentification possible
    assert _journal("REVOCATION", agent_id) is not None
