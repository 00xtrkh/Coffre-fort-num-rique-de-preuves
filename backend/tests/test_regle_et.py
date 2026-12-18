"""Tests P1 : règle « ET » — seuil de fusion ET seuil minimal par modalité (Nissrin)."""

import base64
import importlib.util
import sys
from pathlib import Path
from uuid import uuid4

import cv2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.biometrie.descripteurs import creer_gabarit_empreinte, creer_gabarit_visage
from app.decision import authentification
from app.main import app
from app.securite.chiffrement import chiffrer_gabarit
from app.securite.signatures import message_a_signer
from app.stockage.database import (
    Agent,
    GabaritBiometrique,
    JournalAudit,
    Role,
    SessionLocal,
    init_db,
)

sys.path.insert(0, str(Path(__file__).parent))
from test_biometrie import empreinte_synthetique  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
VISAGE = FIXTURES / "visage_a1.jpg"
EMPREINTE = FIXTURES / "empreinte_reelle.png"
besoin_modele = pytest.mark.skipif(
    importlib.util.find_spec("insightface") is None,
    reason="InsightFace (modèle ArcFace) non installé",
)


@pytest.fixture()
def seuils(monkeypatch):
    """Configuration de test : fusion 0.40, visage ≥ 0.70, empreinte ≥ 0.20."""
    monkeypatch.setenv("AUTH_SEUIL", "0.40")
    monkeypatch.setenv("AUTH_POIDS_VISAGE", "0.55")
    monkeypatch.setenv("AUTH_POIDS_EMPREINTE", "0.45")
    monkeypatch.setenv("AUTH_MIN_VISAGE", "0.70")
    monkeypatch.setenv("AUTH_MIN_EMPREINTE", "0.20")


# ------------------------------------------------------------------ règle seule
def test_deux_modalites_correctes_acceptees(seuils):
    accepte, insuffisantes = authentification.decider({"VISAGE": 0.90, "EMPREINTE": 0.60}, 0.765)
    assert accepte and insuffisantes == ()


def test_visage_authentique_et_empreinte_imposteur_refuse(seuils):
    """Le cas signalé en réunion : le score fusionné passe, mais pas l'empreinte."""
    scores = {"VISAGE": 0.92, "EMPREINTE": 0.05}
    fusion = 0.55 * 0.92 + 0.45 * 0.05  # 0.53 > 0.40
    accepte, insuffisantes = authentification.decider(scores, fusion)
    assert not accepte
    assert insuffisantes == ("EMPREINTE",)


def test_visage_imposteur_et_empreinte_authentique_refuse(seuils):
    scores = {"VISAGE": 0.50, "EMPREINTE": 1.00}
    accepte, insuffisantes = authentification.decider(scores, 0.55 * 0.50 + 0.45)
    assert not accepte
    assert insuffisantes == ("VISAGE",)


def test_fusion_insuffisante_refusee_meme_si_minima_atteints(seuils, monkeypatch):
    monkeypatch.setenv("AUTH_SEUIL", "0.90")
    accepte, insuffisantes = authentification.decider({"VISAGE": 0.80, "EMPREINTE": 0.30}, 0.575)
    assert not accepte and insuffisantes == ()


def test_sans_variables_minimales_les_seuils_calibres_s_appliquent(monkeypatch):
    """Sans AUTH_MIN_*, la règle « ET » reste active avec les valeurs F9."""
    monkeypatch.delenv("AUTH_MIN_VISAGE", raising=False)
    monkeypatch.delenv("AUTH_MIN_EMPREINTE", raising=False)
    # Visage très proche mais empreinte nulle : le score fusionné passe,
    # l'empreinte sous son minimum calibré fait échouer la règle « ET ».
    assert authentification.seuils_minimaux() == {
        "VISAGE": 0.6683,
        "EMPREINTE": 0.2124,
    }
    assert authentification.decider({"VISAGE": 0.92, "EMPREINTE": 0.0}, 0.506)[0] is False
    assert authentification.seuil() == 0.348


def test_seuil_minimal_invalide_refuse(monkeypatch):
    monkeypatch.setenv("AUTH_MIN_EMPREINTE", "1.5")
    with pytest.raises(ValueError):
        authentification.seuils_minimaux()


def test_evaluer_applique_la_regle_et(seuils, monkeypatch):
    monkeypatch.setitem(authentification.COMPARATEURS, "VISAGE", lambda g, c: 0.92)
    monkeypatch.setitem(authentification.COMPARATEURS, "EMPREINTE", lambda g, c: 0.05)
    resultat = authentification.evaluer({"VISAGE": b"g", "EMPREINTE": b"g"}, {"VISAGE": b"c", "EMPREINTE": b"c"})
    assert resultat.score_fusion >= 0.40
    assert resultat.accepte is False
    assert resultat.modalites_insuffisantes == ("EMPREINTE",)


# ------------------------------------------------------------------ parcours F2 réel
def _agent_reel() -> tuple[Agent, Ed25519PrivateKey]:
    init_db()
    with SessionLocal() as db:
        cle = Ed25519PrivateKey.generate()
        agent = Agent(
            id=str(uuid4()),
            pseudonyme=f"regle-et-{uuid4().hex[:8]}",
            role_id=db.scalar(select(Role.id).where(Role.nom == "DEPOSANT")),
            statut="ACTIF",
            cle_publique=cle.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            ),
        )
        db.add(agent)
        db.flush()
        for modalite, gabarit in {
            "VISAGE": creer_gabarit_visage(VISAGE.read_bytes()),
            "EMPREINTE": creer_gabarit_empreinte(EMPREINTE.read_bytes()),
        }.items():
            chiffre, iv = chiffrer_gabarit(gabarit, agent.id, modalite)
            db.add(GabaritBiometrique(id=str(uuid4()), agent_id=agent.id, modalite=modalite,
                                      gabarit_chiffre=chiffre, iv=iv))
        db.commit()
        db.refresh(agent)
        db.expunge(agent)
        return agent, cle


def _connexion(client: TestClient, agent: Agent, cle: Ed25519PrivateKey, visage: bytes, empreinte: bytes):
    nonce = client.post("/auth/defi", json={"agent_id": agent.id}).json()["nonce"]
    signature = base64.urlsafe_b64encode(
        cle.sign(message_a_signer(base64.urlsafe_b64decode(nonce.encode()), visage, empreinte))
    ).decode()
    return client.post(
        "/auth/verifier",
        data={"agent_id": agent.id, "nonce": nonce, "signature": signature},
        files={"visage": ("v.jpg", visage, "image/jpeg"), "empreinte": ("e.png", empreinte, "image/png")},
    )


@besoin_modele
def test_e2e_vrai_visage_avec_mauvaise_empreinte_refuse(seuils):
    """E2E P1 : le vrai agent passe ; son visage avec l'empreinte d'un autre doigt est refusé."""
    client = TestClient(app)
    agent, cle = _agent_reel()
    visage = VISAGE.read_bytes()
    ok, autre_doigt = cv2.imencode(".png", empreinte_synthetique(7))
    assert ok

    refus = _connexion(client, agent, cle, visage, autre_doigt.tobytes())
    assert refus.status_code == 401, refus.text

    acces = _connexion(client, agent, cle, visage, EMPREINTE.read_bytes())
    assert acces.status_code == 200, acces.text

    with SessionLocal() as db:
        actions = db.scalars(select(JournalAudit.action).where(JournalAudit.agent_id == agent.id)).all()
    assert "AUTH_REFUS" in actions and "AUTH_OK" in actions
