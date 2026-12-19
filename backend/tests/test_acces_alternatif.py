import base64
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pyotp
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, inspect as sa_inspect, select, text, update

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
    _installer_protections_journal,
    assurer_colonne_pas_totp,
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
        chiffre, iv = chiffrer_secret(secret.encode(), agent_id)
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
        db.execute(text("DROP TRIGGER IF EXISTS journal_audit_refuser_delete"))
        db.execute(text("DROP TRIGGER IF EXISTS journal_audit_refuser_update"))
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
    _installer_protections_journal()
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


def test_consommation_quota_conditionnelle_ne_peut_pas_depassement() -> None:
    from app.api.auth_alternatif import _consommer_quota

    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        demande = DemandeAccesAlterne(
            id=str(uuid4()),
            demandeur_id=demandeur.id,
            statut="APPROUVEE",
            motif="capteur hors service",
            date_demande=datetime.now(UTC),
            expire_a=datetime.now(UTC) + timedelta(minutes=5),
            utilisations=0,
            quota_utilisations=1,
        )
        db.add(demande)
        db.commit()
        demande_id = demande.id

        maintenant = datetime.now(UTC)
        assert _consommer_quota(db, demande_id, maintenant)
        db.commit()
        # Une deuxième requête, même si elle avait lu l'ancienne valeur,
        # ne peut pas dépasser le quota grâce au prédicat SQL atomique.
        assert not _consommer_quota(db, demande_id, maintenant)
        db.rollback()

    with SessionLocal() as db:
        demande = db.get(DemandeAccesAlterne, demande_id)
        assert demande is not None
        assert demande.utilisations == 1


def test_decision_conditionnelle_ne_peut_pas_etre_remplacee() -> None:
    from app.api.auth_alternatif import _enregistrer_decision

    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        premier_validateur, _, _ = _creer_agent(db, "ENQUETEUR")
        second_validateur, _, _ = _creer_agent(db, "ENQUETEUR")
        demande = DemandeAccesAlterne(
            id=str(uuid4()),
            demandeur_id=demandeur.id,
            statut="EN_ATTENTE",
            motif="capteur hors service",
            date_demande=datetime.now(UTC),
            expire_a=datetime.now(UTC) + timedelta(minutes=5),
            utilisations=0,
            quota_utilisations=1,
        )
        db.add(demande)
        db.commit()
        demande_id = demande.id

        maintenant = datetime.now(UTC)
        assert _enregistrer_decision(
            db, demande_id, premier_validateur.id, "APPROUVEE", maintenant
        )
        db.commit()
        assert not _enregistrer_decision(
            db, demande_id, second_validateur.id, "REFUSEE", maintenant
        )
        db.rollback()

    with SessionLocal() as db:
        demande = db.get(DemandeAccesAlterne, demande_id)
        assert demande is not None
        assert demande.statut == "APPROUVEE"
        assert demande.validateur_id == premier_validateur.id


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


def test_creation_demande_est_annulee_si_audit_indisponible(monkeypatch) -> None:
    from app.api import auth_alternatif as api_auth

    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)

    def audit_indisponible(*args, **kwargs):
        raise RuntimeError("audit indisponible")

    monkeypatch.setattr(api_auth, "journaliser", audit_indisponible)
    with TestClient(app) as client:
        response = client.post(
            "/auth/alternatif/demande",
            json={"agent_id": demandeur.id, "motif": "capteur hors service"},
        )

    assert response.status_code == 503
    with SessionLocal() as db:
        assert not list(db.execute(select(DemandeAccesAlterne)).scalars())


def test_decision_est_annulee_si_audit_indisponible(monkeypatch) -> None:
    from app.api import auth_alternatif as api_auth

    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        jeton = _jeton(validateur, "ENQUETEUR")

    def audit_indisponible(*args, **kwargs):
        raise RuntimeError("audit indisponible")

    monkeypatch.setattr(api_auth, "journaliser", audit_indisponible)
    with TestClient(app) as client:
        response = _valider(client, jeton, demande["demande_id"])

    assert response.status_code == 503
    with SessionLocal() as db:
        demande_db = db.get(DemandeAccesAlterne, demande["demande_id"])
        assert demande_db is not None
        assert demande_db.statut == "EN_ATTENTE"
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.agent_id == validateur.id
                )
            ).scalars()
        )
        assert "ACCES_ALTERNATIF_VALIDATION" not in actions


def test_quota_et_session_ne_sont_pas_valides_si_audit_indisponible(
    monkeypatch,
) -> None:
    from app.api import auth_alternatif as api_auth

    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        assert _valider(
            client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"]
        ).status_code == 200
        nonce = _defi(client, demandeur)

    def audit_indisponible(*args, **kwargs):
        raise RuntimeError("audit indisponible")

    monkeypatch.setattr(api_auth, "journaliser", audit_indisponible)
    with TestClient(app) as client:
        response = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )

    assert response.status_code == 503
    with SessionLocal() as db:
        demande_db = db.get(DemandeAccesAlterne, demande["demande_id"])
        nonce_db = db.execute(
            select(DefiNonce).where(DefiNonce.nonce == base64.urlsafe_b64decode(nonce))
        ).scalar_one()
        assert demande_db is not None
        assert demande_db.utilisations == 0
        assert nonce_db.utilise is True
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.agent_id == demandeur.id
                )
            ).scalars()
        )
        assert "ACCES_ALTERNATIF_OK" not in actions


@pytest.mark.parametrize("role", ["ADMINISTRATEUR", "AUDITEUR"])
def test_validation_alternee_refusee_pour_admin_et_auditeur(role: str) -> None:
    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, role)

    jeton = _jeton(validateur, role)
    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        response = _valider(client, jeton, demande["demande_id"])

    assert response.status_code == 403
    with SessionLocal() as db:
        demande_db = db.get(DemandeAccesAlterne, demande["demande_id"])
        assert demande_db is not None
        assert demande_db.statut == "EN_ATTENTE"


@pytest.mark.parametrize("role", ["DEPOSANT", "ENQUETEUR"])
def test_validation_alternee_acceptee_pour_deposant_et_enqueteur(role: str) -> None:
    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, role)

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        response = _valider(client, _jeton(validateur, role), demande["demande_id"])

    assert response.status_code == 200, response.text
    assert response.json()["statut"] == "APPROUVEE"


def test_validation_alternee_refusee_en_portee_consultation() -> None:
    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        response = _valider(
            client,
            _jeton(validateur, "ENQUETEUR", PORTEE_CONSULTATION),
            demande["demande_id"],
        )

    assert response.status_code == 403


def test_demande_et_verifier_agent_inconnu_sans_journal() -> None:
    inconnu = SimpleNamespace(id=str(uuid4()))
    with TestClient(app) as client:
        demande = client.post(
            "/auth/alternatif/demande",
            json={"agent_id": inconnu.id, "motif": "capteur hors service"},
        )
        verifier = _verifier(
            client,
            inconnu,
            str(uuid4()),
            Ed25519PrivateKey.generate(),
            "AA==",
            code_totp="000000",
        )

    assert demande.status_code == 401
    assert verifier.status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(JournalAudit).limit(1)) is None


def test_refus_non_credenciaux_ne_comptent_pas_comme_echecs() -> None:
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")
        avec_acces, _, _ = _creer_agent(db)
        db.get(AccesAlternatif, avec_acces.id).actif = False
        db.commit()

    with TestClient(app) as client:
        demande_inactive = client.post(
            "/auth/alternatif/demande",
            json={"agent_id": avec_acces.id, "motif": "capteur hors service"},
        )
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])

        # Demande inexistante pour un agent actif : refus sans compteur.
        nonce = _defi(client, demandeur)
        avec_mauvaise_demande = _verifier(
            client,
            demandeur,
            str(uuid4()),
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )
        # Demande expirée : refus sans compteur.
        nonce = _defi(client, demandeur)
        with SessionLocal() as db:
            db.execute(
                update(DemandeAccesAlterne)
                .where(DemandeAccesAlterne.id == demande["demande_id"])
                .values(expire_a=datetime.now(UTC) - timedelta(seconds=1))
            )
            db.commit()
        expiree = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )
        with SessionLocal() as db:
            db.execute(
                update(DemandeAccesAlterne)
                .where(DemandeAccesAlterne.id == demande["demande_id"])
                .values(
                    expire_a=datetime.now(UTC) + timedelta(minutes=5),
                    utilisations=1,
                    quota_utilisations=1,
                )
            )
            db.commit()
        nonce = _defi(client, demandeur)
        quota = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )
        with SessionLocal() as db:
            db.execute(
                update(DemandeAccesAlterne)
                .where(DemandeAccesAlterne.id == demande["demande_id"])
                .values(utilisations=0, quota_utilisations=1)
            )
            db.commit()
        # Nonce mal formé (longueur base64 invalide) : refus sans compteur.
        nonce_mal_forme = client.post(
            "/auth/alternatif/verifier",
            data={
                "agent_id": demandeur.id,
                "demande_id": demande["demande_id"],
                "nonce": "a",
                "signature": "a",
                "mot_de_passe": MOT_DE_PASSE,
                "code_totp": pyotp.TOTP(secret).now(),
            },
        )

    assert demande_inactive.status_code == 401
    assert avec_mauvaise_demande.status_code == 401
    assert expiree.status_code == 401
    assert quota.status_code == 401
    assert nonce_mal_forme.status_code == 401
    with SessionLocal() as db:
        for agent_id in (avec_acces.id, demandeur.id):
            agent = db.get(Agent, agent_id)
            assert agent is not None
            assert agent.echecs_consecutifs == 0


def test_mauvais_identifiants_incrementent_le_compteur(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_MAX_ECHECS", "10")
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    mauvaise_cle = Ed25519PrivateKey.generate()
    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])

        nonce = _defi(client, demandeur)
        signature = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            mauvaise_cle,
            nonce,
            code_totp=pyotp.TOTP(secret).now(),
        )
        assert signature.status_code == 401
        with SessionLocal() as db:
            assert db.get(Agent, demandeur.id).echecs_consecutifs == 0

        nonce = _defi(client, demandeur)
        mot_de_passe = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            mot_de_passe="mauvais-mot-de-passe",
            code_totp=pyotp.TOTP(secret).now(),
        )
        assert mot_de_passe.status_code == 401
        with SessionLocal() as db:
            assert db.get(Agent, demandeur.id).echecs_consecutifs == 1

        nonce = _defi(client, demandeur)
        totp = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp="000000",
        )
        assert totp.status_code == 401
        with SessionLocal() as db:
            assert db.get(Agent, demandeur.id).echecs_consecutifs == 2


def test_rejeu_nonce_alternatif_refuse_sans_consommer_le_quota(
    monkeypatch,
) -> None:
    monkeypatch.setenv("AUTH_ALTERNE_QUOTA", "2")
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        _valider(client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"])
        nonce = _defi(client, demandeur)
        pas = int(datetime.now(UTC).timestamp()) // 30
        code = pyotp.TOTP(secret).at(datetime.fromtimestamp(pas * 30, UTC))
        premiere = _verifier(
            client, demandeur, demande["demande_id"], cle, nonce, code_totp=code
        )
        # Code TOTP du pas suivant pour que le refus vienne bien du nonce rejoué.
        code_suivant = pyotp.TOTP(secret).at(
            datetime.fromtimestamp((pas + 1) * 30, UTC)
        )
        rejeu = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce,
            code_totp=code_suivant,
        )

    assert premiere.status_code == 200
    assert rejeu.status_code == 401
    with SessionLocal() as db:
        demande_db = db.get(DemandeAccesAlterne, demande["demande_id"])
        assert demande_db is not None
        assert demande_db.utilisations == 1
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.agent_id == demandeur.id
                )
            ).scalars()
        )
    assert "ACCES_ALTERNATIF_OK" in actions
    assert actions.count("ACCES_ALTERNATIF_REFUS") >= 1


def test_rejeu_code_totp_refuse_meme_avec_un_nouveau_nonce(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_ALTERNE_QUOTA", "2")
    with SessionLocal() as db:
        demandeur, cle, secret = _creer_agent(db)
        validateur, _, _ = _creer_agent(db, "ENQUETEUR")

    with TestClient(app) as client:
        demande = _demande(client, demandeur)
        assert (
            _valider(
                client, _jeton(validateur, "ENQUETEUR"), demande["demande_id"]
            ).status_code
            == 200
        )
        pas = int(datetime.now(UTC).timestamp()) // 30
        code = pyotp.TOTP(secret).at(datetime.fromtimestamp(pas * 30, UTC))
        nonce = _defi(client, demandeur)
        premiere = _verifier(
            client, demandeur, demande["demande_id"], cle, nonce, code_totp=code
        )
        nonce_rejeu = _defi(client, demandeur)
        rejeu = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce_rejeu,
            code_totp=code,
        )
        nonce_suivant = _defi(client, demandeur)
        code_suivant = pyotp.TOTP(secret).at(
            datetime.fromtimestamp((pas + 1) * 30, UTC)
        )
        suivante = _verifier(
            client,
            demandeur,
            demande["demande_id"],
            cle,
            nonce_suivant,
            code_totp=code_suivant,
        )

    assert premiere.status_code == 200
    assert rejeu.status_code == 401
    assert suivante.status_code == 200
    with SessionLocal() as db:
        demande_db = db.get(DemandeAccesAlterne, demande["demande_id"])
        assert demande_db is not None
        assert demande_db.utilisations == 2
        agent_db = db.get(Agent, demandeur.id)
        assert agent_db is not None
        assert agent_db.echecs_consecutifs == 0
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.agent_id == demandeur.id
                )
            ).scalars()
        )
    assert actions.count("ACCES_ALTERNATIF_OK") == 2
    assert "ACCES_ALTERNATIF_REFUS" in actions


def test_ancienne_base_f8_recoit_la_colonne_pas_totp(tmp_path) -> None:
    moteur = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    try:
        with moteur.begin() as connexion:
            connexion.execute(
                text(
                    "CREATE TABLE acces_alternatif ("
                    "agent_id VARCHAR(36) PRIMARY KEY, "
                    "mot_de_passe_hash VARCHAR(255), "
                    "totp_secret_chiffre BLOB, iv BLOB, actif BOOLEAN)"
                )
            )
        assurer_colonne_pas_totp(moteur)
        colonnes = {
            colonne["name"]
            for colonne in sa_inspect(moteur).get_columns("acces_alternatif")
        }
        assert "dernier_pas_totp" in colonnes
        # L'ajout est idempotent au redémarrage.
        assurer_colonne_pas_totp(moteur)
    finally:
        moteur.dispose()


def test_limitation_debit_alternatif_429(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_AUTH_ALT_DEMANDE_MAX", "1")
    with SessionLocal() as db:
        demandeur, _, _ = _creer_agent(db)

    with TestClient(app) as client:
        premiere = client.post(
            "/auth/alternatif/demande",
            json={"agent_id": demandeur.id, "motif": "capteur hors service"},
        )
        seconde = client.post(
            "/auth/alternatif/demande",
            json={"agent_id": demandeur.id, "motif": "capteur hors service"},
        )

    assert premiere.status_code == 201
    assert seconde.status_code == 429
    assert int(seconde.headers["Retry-After"]) >= 1
