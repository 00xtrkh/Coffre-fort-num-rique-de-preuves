import base64
import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text, update

from app.biometrie.descripteurs import (
    creer_gabarit_empreinte,
    creer_gabarit_visage,
)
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
    _installer_protections_journal,
    init_db,
)

ROLE_IDS = {"DEPOSANT": 1, "ENQUETEUR": 2, "ADMINISTRATEUR": 3, "AUDITEUR": 4}
FIXTURES = Path(__file__).parent / "fixtures"
VISAGE = FIXTURES / "visage_a1.jpg"
EMPREINTE = FIXTURES / "empreinte_reelle.png"
INSIGHTFACE_INSTALLE = importlib.util.find_spec("insightface") is not None
besoin_modele = pytest.mark.skipif(
    not INSIGHTFACE_INSTALLE, reason="InsightFace (modèle ArcFace) non installé"
)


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
    avec_gabarits: bool = True,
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
    db.flush()

    if avec_gabarits:
        visage = visage or VISAGE.read_bytes()
        empreinte = empreinte or EMPREINTE.read_bytes()
        gabarits = {
            "VISAGE": creer_gabarit_visage(visage),
            "EMPREINTE": creer_gabarit_empreinte(empreinte),
        }
    else:
        visage = visage or b"visage-factice"
        empreinte = empreinte or b"empreinte-factice"
        gabarits = {
            "VISAGE": b"gabarit-visage-factice",
            "EMPREINTE": b"gabarit-empreinte-factice",
        }

    for modalite, gabarit in gabarits.items():
        chiffre, iv = chiffrer_gabarit(gabarit, agent.id, modalite)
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
        "visage": ("visage.jpg", visage, "image/jpeg"),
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
        db.execute(text("DROP TRIGGER IF EXISTS journal_audit_refuser_delete"))
        db.execute(text("DROP TRIGGER IF EXISTS journal_audit_refuser_update"))
        for modele in (JournalAudit, DefiNonce, GabaritBiometrique, Agent):
            db.execute(delete(modele))
        db.commit()
    _installer_protections_journal()
    yield


@besoin_modele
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


@besoin_modele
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
        agent, cle, visage, empreinte = _seed_agent(db, avec_gabarits=False)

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
        agent, cle, visage, empreinte = _seed_agent(db, avec_gabarits=False)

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
        agent, cle, visage, empreinte = _seed_agent(db, avec_gabarits=False)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        signature = _signer(cle, defi["nonce"], visage, empreinte)
        response = _verifier(
            client,
            agent,
            cle,
            defi,
            b"autres-octets-visage",
            b"autres-octets-empreinte",
            signature=signature,
        )

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)


def test_agent_suspendu_refuse() -> None:
    with SessionLocal() as db:
        agent, _, _, _ = _seed_agent(db, statut="SUSPENDU", avec_gabarits=False)

    with TestClient(app) as client:
        response = client.post("/auth/defi", json={"agent_id": agent.id})

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)


def test_score_sous_le_seuil_refuse(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.decision import authentification

    monkeypatch.setattr(
        authentification,
        "COMPARATEURS",
        {"VISAGE": lambda gabarit, capture: 0.1, "EMPREINTE": lambda gabarit, capture: 0.1},
    )

    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db, avec_gabarits=False)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 401
    assert "AUTH_REFUS" in _actions(agent.id)
    assert _echecs(agent.id) == 1


def test_verrouillage_apres_n_echecs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_MAX_ECHECS", "3")
    monkeypatch.setenv("AUTH_DUREE_VERROU", "600")

    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(db, avec_gabarits=False)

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
        agent, cle, _, _ = _seed_agent(db, avec_gabarits=False)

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
    detail = response.json()["detail"]
    assert detail.startswith("Capture invalide")
    assert "VISAGE" in detail
    assert _echecs(agent.id) == 0


def test_nonce_consomme_meme_apres_capture_invalide() -> None:
    with SessionLocal() as db:
        agent, cle, _, _ = _seed_agent(db, avec_gabarits=False)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        signature = _signer(
            cle, defi["nonce"], b"pas une image", b"pas une image"
        )
        premiere = client.post(
            "/auth/verifier",
            data={
                "agent_id": agent.id,
                "nonce": defi["nonce"],
                "signature": signature,
            },
            files=_fichiers(b"pas une image", b"pas une image"),
        )
        seconde = client.post(
            "/auth/verifier",
            data={
                "agent_id": agent.id,
                "nonce": defi["nonce"],
                "signature": signature,
            },
            files=_fichiers(b"pas une image", b"pas une image"),
        )

    assert premiere.status_code == 400
    assert seconde.status_code == 401
    assert "AUTH_REJEU" in _actions(agent.id)
    assert _echecs(agent.id) == 0


def test_evaluer_prefixe_la_modalite_en_erreur(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.biometrie.erreurs import QualiteInsuffisante
    from app.decision import authentification

    def echec_visage(gabarit: bytes, capture: bytes) -> float:
        raise QualiteInsuffisante("Aucun visage détecté")

    monkeypatch.setitem(authentification.COMPARATEURS, "VISAGE", echec_visage)
    with pytest.raises(QualiteInsuffisante, match="VISAGE.*Aucun visage"):
        authentification.evaluer(
            {"VISAGE": b"g", "EMPREINTE": b"e"},
            {"VISAGE": b"c", "EMPREINTE": b"c"},
        )


def test_succes_authentification_et_audit_sont_valides_ensemble(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import auth as api_auth

    monkeypatch.setattr(api_auth, "_charger_gabarits", lambda *_: {})
    monkeypatch.setattr(
        api_auth, "evaluer", lambda *_: SimpleNamespace(accepte=True)
    )
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(
            db,
            avec_gabarits=False,
            visage=VISAGE.read_bytes(),
            empreinte=EMPREINTE.read_bytes(),
        )

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 200
    assert _actions(agent.id) == ["AUTH_OK"]


def test_echec_audit_annule_la_reinitialisation_des_compteurs_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import auth as api_auth

    monkeypatch.setattr(api_auth, "_charger_gabarits", lambda *_: {})
    monkeypatch.setattr(
        api_auth, "evaluer", lambda *_: SimpleNamespace(accepte=True)
    )
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(
            db,
            avec_gabarits=False,
            visage=VISAGE.read_bytes(),
            empreinte=EMPREINTE.read_bytes(),
        )
        agent_id = agent.id
        db.execute(
            update(Agent)
            .where(Agent.id == agent_id)
            .values(echecs_consecutifs=2)
        )
        db.commit()

    def journal_indisponible(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(api_auth, "journaliser", journal_indisponible)
    with TestClient(app) as client:
        reference_agent = SimpleNamespace(id=agent_id)
        defi = _defi(client, reference_agent)
        response = _verifier(
            client, reference_agent, cle, defi, visage, empreinte
        )

    assert response.status_code == 503
    assert _echecs(agent_id) == 2
    assert "AUTH_OK" not in _actions(agent_id)


def test_p3_refuse_une_capture_classee_comme_attaque(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api import auth as api_auth

    monkeypatch.setattr(api_auth, "est_active", lambda: True)
    monkeypatch.setattr(
        api_auth.module_visage,
        "evaluer_vivant",
        lambda _: (SimpleNamespace(accepte=False), None),
    )
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(
            db,
            avec_gabarits=False,
            visage=VISAGE.read_bytes(),
            empreinte=EMPREINTE.read_bytes(),
        )

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 401
    assert _actions(agent.id) == ["AUTH_REFUS"]


def test_p3_laisse_passer_un_visage_reel_et_reutilise_son_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import auth as api_auth

    import numpy as np

    scores_transmis = []
    monkeypatch.setattr(api_auth, "est_active", lambda: True)
    monkeypatch.setattr(api_auth, "_charger_gabarits", lambda *_: {"VISAGE": b"gabarit"})
    monkeypatch.setattr(api_auth.module_visage, "depuis_octets", lambda _: np.ones(512))
    monkeypatch.setattr(api_auth.module_visage, "comparer", lambda *_: 0.8)
    monkeypatch.setattr(
        api_auth.module_visage,
        "evaluer_vivant",
        lambda _: (SimpleNamespace(accepte=True), np.ones(512)),
    )

    def accepter(gabarits, captures, scores_precalcules):
        scores_transmis.append(scores_precalcules)
        return SimpleNamespace(accepte=True)

    monkeypatch.setattr(api_auth, "evaluer", accepter)
    with SessionLocal() as db:
        agent, cle, visage, empreinte = _seed_agent(
            db,
            avec_gabarits=False,
            visage=VISAGE.read_bytes(),
            empreinte=EMPREINTE.read_bytes(),
        )

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(client, agent, cle, defi, visage, empreinte)

    assert response.status_code == 200, response.text
    assert scores_transmis == [{"VISAGE": 0.9}]
    assert _actions(agent.id) == ["AUTH_OK"]


def test_agent_inconnu_ne_gonfle_pas_le_journal_ni_les_echecs() -> None:
    with TestClient(app) as client:
        defi = client.post(
            "/auth/defi", json={"agent_id": str(uuid4())}
        )
        verifier = client.post(
            "/auth/verifier",
            data={
                "agent_id": str(uuid4()),
                "nonce": "AA==",
                "signature": "AA==",
            },
            files=_fichiers(b"visage", b"empreinte"),
        )

    assert defi.status_code == 401
    assert verifier.status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(JournalAudit).limit(1)) is None


def test_agent_suspendu_refuse_sans_incrementer_ses_echecs() -> None:
    with SessionLocal() as db:
        agent, _, _, _ = _seed_agent(db, statut="SUSPENDU", avec_gabarits=False)

    with TestClient(app) as client:
        response = client.post("/auth/defi", json={"agent_id": agent.id})

    assert response.status_code == 401
    assert _echecs(agent.id) == 0


def test_verrou_actif_non_prolonge_et_verrou_expire_repart_a_un(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.securite.etat_agent import enregistrer_echec

    monkeypatch.setenv("AUTH_MAX_ECHECS", "3")
    monkeypatch.setenv("AUTH_DUREE_VERROU", "600")
    with SessionLocal() as db:
        agent, _, _, _ = _seed_agent(db, avec_gabarits=False)
        agent_id = agent.id

    with SessionLocal() as db:
        agent = db.get(Agent, agent_id)
        assert agent is not None
        verrou_initial = datetime.now(UTC) + timedelta(seconds=300)
        agent.echecs_consecutifs = 2
        agent.verrouille_jusqua = verrou_initial
        db.commit()

        enregistrer_echec(db, agent)
        db.refresh(agent)
        assert agent.echecs_consecutifs == 2
        assert agent.verrouille_jusqua is not None
        from app.securite.etat_agent import en_utc

        assert en_utc(agent.verrouille_jusqua) == en_utc(verrou_initial)

        agent.verrouille_jusqua = datetime.now(UTC) - timedelta(seconds=1)
        agent.echecs_consecutifs = 2
        db.commit()
        enregistrer_echec(db, agent)
        db.refresh(agent)
        assert agent.echecs_consecutifs == 1
        assert agent.verrouille_jusqua is None

        enregistrer_echec(db, agent)
        db.refresh(agent)
        assert agent.echecs_consecutifs == 2
        assert agent.verrouille_jusqua is None

        enregistrer_echec(db, agent)
        db.refresh(agent)
        assert agent.echecs_consecutifs == 3
        assert agent.verrouille_jusqua is not None
        assert en_utc(agent.verrouille_jusqua) > datetime.now(UTC)


def test_capture_trop_volumineuse_413_sans_consommer_le_nonce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_MAX_CAPTURE_BYTES", "10")
    with SessionLocal() as db:
        agent, cle, _, _ = _seed_agent(db, avec_gabarits=False)

    with TestClient(app) as client:
        defi = _defi(client, agent)
        response = _verifier(
            client,
            agent,
            cle,
            defi,
            b"x" * 11,
            b"y" * 11,
        )

    assert response.status_code == 413
    assert _echecs(agent.id) == 0
    with SessionLocal() as db:
        nonce_db = db.execute(
            select(DefiNonce).where(
                DefiNonce.nonce == base64.urlsafe_b64decode(defi["nonce"])
            )
        ).scalar_one()
        assert nonce_db.utilise is False


def test_limitation_de_debit_renvoie_429_et_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.securite.limitation import reinitialiser_limiteur

    monkeypatch.setenv("RATE_LIMIT_AUTH_DEFI_MAX", "1")
    with SessionLocal() as db:
        agent, _, _, _ = _seed_agent(db, avec_gabarits=False)
    with TestClient(app) as client:
        premiere = client.post("/auth/defi", json={"agent_id": agent.id})
        seconde = client.post("/auth/defi", json={"agent_id": agent.id})
        reinitialiser_limiteur()
        apres_reinitialisation = client.post(
            "/auth/defi", json={"agent_id": agent.id}
        )

    assert premiere.status_code == 200
    assert seconde.status_code == 429
    assert int(seconde.headers["Retry-After"]) >= 1
    assert apres_reinitialisation.status_code == 200
