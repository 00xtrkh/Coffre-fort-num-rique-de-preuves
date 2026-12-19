"""Tests F1 : enrôlement d'un agent par un administrateur (Nissrin)."""

import base64
import importlib.util
from pathlib import Path
from uuid import UUID, uuid4

import cv2
import numpy as np
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.biometrie.descripteurs import deserialiser_empreinte, deserialiser_visage
from app.main import app
from app.securite.chiffrement import dechiffrer_gabarit
from app.securite.jetons import PORTEE_CONSULTATION, creer_jeton
from app.securite.signatures import message_a_signer
from app.stockage.database import (
    Agent,
    GabaritBiometrique,
    JournalAudit,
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
def _cle() -> tuple[Ed25519PrivateKey, str]:
    privee = Ed25519PrivateKey.generate()
    publique = privee.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return privee, base64.urlsafe_b64encode(publique).decode()


def _creer_agent(role_nom: str, statut: str = "ACTIF") -> Agent:
    init_db()
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.nom == role_nom))
        _, publique = _cle()
        agent = Agent(
            id=str(uuid4()),
            pseudonyme=f"{role_nom.lower()}-{uuid4().hex[:8]}",
            role_id=role.id,
            statut=statut,
            cle_publique=base64.urlsafe_b64decode(publique),
        )
        db.add(agent)
        db.commit()
        db.refresh(agent)
        agent.role  # charge la relation avant de fermer la session
        db.expunge(agent)
        return agent


def _entete(agent: Agent, portee: str | None = None) -> dict:
    options = {"portee": portee} if portee else {}
    return {"Authorization": f"Bearer {creer_jeton(agent, **options)}"}


def _formulaire(pseudonyme: str, cle_publique: str, role: str = "ENQUETEUR") -> dict:
    return {"pseudonyme": pseudonyme, "role": role, "cle_publique": cle_publique}


def _fichiers(visages: list[bytes], empreintes: list[bytes]) -> list:
    return [("visages", (f"v{i}.jpg", v, "image/jpeg")) for i, v in enumerate(visages)] + [
        ("empreintes", (f"e{i}.png", e, "image/png")) for i, e in enumerate(empreintes)
    ]


def _image_grise() -> bytes:
    ok, png = cv2.imencode(".png", np.full((480, 640, 3), 128, np.uint8))
    assert ok
    return png.tobytes()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def admin() -> Agent:
    return _creer_agent("ADMINISTRATEUR")


# ------------------------------------------------------------------ contrôle d'accès
def test_enrolement_sans_jeton_401(client):
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        data=_formulaire("sans-jeton", publique),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 401


@pytest.mark.parametrize("role", ["DEPOSANT", "ENQUETEUR", "AUDITEUR"])
def test_enrolement_role_non_administrateur_403(client, role):
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        headers=_entete(_creer_agent(role)),
        data=_formulaire(f"refuse-{uuid4().hex[:6]}", publique),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 403


def test_enrolement_portee_consultation_403(client, admin):
    """Une session dégradée (F8, portée CONSULTATION) ne peut pas enrôler."""
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        headers=_entete(admin, PORTEE_CONSULTATION),
        data=_formulaire(f"degrade-{uuid4().hex[:6]}", publique),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 403


def test_administrateur_revoque_ne_peut_plus_enroler(client):
    admin_revoque = _creer_agent("ADMINISTRATEUR", statut="REVOQUE")
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        headers=_entete(admin_revoque),
        data=_formulaire(f"apres-revoc-{uuid4().hex[:6]}", publique),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 403


def test_liste_agents_reservee_administrateur(client, admin):
    assert client.get("/agents").status_code == 401
    assert client.get("/agents", headers=_entete(_creer_agent("ENQUETEUR"))).status_code == 403
    reponse = client.get("/agents", headers=_entete(admin))
    assert reponse.status_code == 200
    assert any(a["id"] == admin.id for a in reponse.json())


# ------------------------------------------------------------------ validations
def test_cle_publique_invalide_400(client, admin):
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(f"cle-{uuid4().hex[:6]}", "pas-une-cle"),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 400


def test_pseudonyme_invalide_400(client, admin):
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire("A!", publique),
        files=_fichiers([b"x"], [b"y"]),
    )
    assert reponse.status_code == 400


def test_trop_de_captures_400(client, admin):
    _, publique = _cle()
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(f"trop-{uuid4().hex[:6]}", publique),
        files=_fichiers([b"x"] * 4, [b"y"]),
    )
    assert reponse.status_code == 400


def test_image_illisible_refusee_sans_creer_agent(client, admin):
    _, publique = _cle()
    pseudonyme = f"illisible-{uuid4().hex[:6]}"
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(pseudonyme, publique),
        files=_fichiers([b"pas une image"], [EMPREINTE.read_bytes()]),
    )
    assert reponse.status_code == 422
    with SessionLocal() as db:
        assert db.scalar(select(Agent).where(Agent.pseudonyme == pseudonyme)) is None


@besoin_modele
def test_qualite_insuffisante_refusee_sans_creer_agent(client, admin):
    """Une image sans visage est refusée : aucun agent, aucun gabarit créé."""
    _, publique = _cle()
    pseudonyme = f"qualite-{uuid4().hex[:6]}"
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(pseudonyme, publique),
        files=_fichiers([_image_grise()], [EMPREINTE.read_bytes()]),
    )
    assert reponse.status_code == 422
    assert "visage" in reponse.json()["detail"].lower()
    with SessionLocal() as db:
        assert db.scalar(select(Agent).where(Agent.pseudonyme == pseudonyme)) is None


# ------------------------------------------------------------------ parcours complet
@besoin_modele
def test_enrolement_complet_puis_authentification(client, admin):
    """E2E F1 : enrôlement → preuve de possession → activation → gabarits chiffrés → journal → connexion F2."""
    privee, publique = _cle()
    pseudonyme = f"enquetrice-{uuid4().hex[:6]}"
    visage_octets = VISAGE.read_bytes()
    empreinte_octets = EMPREINTE.read_bytes()

    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(pseudonyme, publique),
        files=_fichiers([visage_octets], [empreinte_octets]),
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["statut"] == "EN_ENROLEMENT"
    assert corps["role"] == "ENQUETEUR"
    agent_id = corps["id"]

    with SessionLocal() as db:
        # Deux gabarits chiffrés, lisibles seulement avec la clé maître.
        gabarits = db.scalars(
            select(GabaritBiometrique).where(GabaritBiometrique.agent_id == agent_id)
        ).all()
        assert {g.modalite for g in gabarits} == {"VISAGE", "EMPREINTE"}
        for g in gabarits:
            assert len(g.iv) == 12
            # Aucune image brute en base.
            assert visage_octets[:64] not in g.gabarit_chiffre
            assert empreinte_octets[:64] not in g.gabarit_chiffre
            clair = dechiffrer_gabarit(g.gabarit_chiffre, g.iv, g.agent_id, g.modalite)
            if g.modalite == "VISAGE":
                assert deserialiser_visage(clair).shape == (512,)
            else:
                assert len(deserialiser_empreinte(clair)) == 1
        assert len({g.iv for g in gabarits}) == 2  # un IV différent par gabarit

        # Journal : ENROLEMENT écrit par l'administrateur, sur l'agent créé.
        entree = db.scalar(
            select(JournalAudit)
            .where(JournalAudit.action == "ENROLEMENT", JournalAudit.ressource_id == agent_id)
        )
        assert entree is not None
        assert UUID(entree.agent_id) == UUID(admin.id)

    # L'agent apparaît dans la liste de l'administrateur.
    liste = client.get("/agents", headers=_entete(admin)).json()
    assert any(a["id"] == agent_id and a["statut"] == "EN_ENROLEMENT" for a in liste)

    # Le nouvel agent peut s'authentifier en F2 avec sa clé privée.
    defi = client.post("/auth/defi", json={"agent_id": agent_id}).json()
    nonce = base64.urlsafe_b64decode(defi["nonce"].encode())
    signature = base64.urlsafe_b64encode(
        privee.sign(message_a_signer(nonce, visage_octets, empreinte_octets))
    ).decode()
    connexion = client.post(
        "/auth/verifier",
        data={"agent_id": agent_id, "nonce": defi["nonce"], "signature": signature},
        files={
            "visage": ("visage.jpg", visage_octets, "image/jpeg"),
            "empreinte": ("empreinte.png", empreinte_octets, "image/png"),
        },
    )
    assert connexion.status_code == 200, connexion.text
    assert connexion.json()["role"] == "ENQUETEUR"


@besoin_modele
def test_pseudonyme_deja_utilise_409(client, admin):
    _, publique = _cle()
    pseudonyme = f"doublon-{uuid4().hex[:6]}"
    fichiers = _fichiers([VISAGE.read_bytes()], [EMPREINTE.read_bytes()])
    premiere = client.post(
        "/agents", headers=_entete(admin), data=_formulaire(pseudonyme, publique), files=fichiers
    )
    assert premiere.status_code == 201, premiere.text
    _, autre_cle = _cle()
    seconde = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(pseudonyme, autre_cle),
        files=_fichiers([VISAGE.read_bytes()], [EMPREINTE.read_bytes()]),
    )
    assert seconde.status_code == 409


# ------------------------------------------------- F1 : clé publique unique
@besoin_modele
def test_cle_publique_deja_utilisee_409(client, admin):
    """Deux agents ne peuvent pas partager la même clé publique."""
    _, publique = _cle()
    premiere = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(f"cle-a-{uuid4().hex[:6]}", publique),
        files=_fichiers([VISAGE.read_bytes()], [EMPREINTE.read_bytes()]),
    )
    assert premiere.status_code == 201, premiere.text
    seconde = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(f"cle-b-{uuid4().hex[:6]}", publique),
        files=_fichiers([VISAGE.read_bytes()], [EMPREINTE.read_bytes()]),
    )
    assert seconde.status_code == 409
    assert "Clé publique" in seconde.json()["detail"]


def test_cle_d_un_agent_revoque_jamais_reutilisee(client, admin):
    """Même révoqué, un agent garde sa clé : elle reste attribuable à lui seul."""
    revoque = _creer_agent("ENQUETEUR", statut="REVOQUE")
    with SessionLocal() as db:
        cle = db.get(Agent, revoque.id).cle_publique
    reponse = client.post(
        "/agents",
        headers=_entete(admin),
        data=_formulaire(f"reprise-{uuid4().hex[:6]}", base64.urlsafe_b64encode(cle).decode()),
        files=_fichiers([VISAGE.read_bytes()], [EMPREINTE.read_bytes()]),
    )
    assert reponse.status_code == 409


def test_contrainte_unique_en_base():
    """La base refuse elle-même un doublon (cas de deux requêtes simultanées)."""
    from sqlalchemy.exc import IntegrityError

    existant = _creer_agent("ENQUETEUR")
    with SessionLocal() as db:
        cle = db.get(Agent, existant.id).cle_publique
        db.add(
            Agent(
                id=str(uuid4()),
                pseudonyme=f"copie-{uuid4().hex[:8]}",
                role_id=existant.role_id,
                statut="ACTIF",
                cle_publique=cle,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def _ancienne_base():
    """Base SQLite créée avant la contrainte : table agent sans index unique."""
    from sqlalchemy import create_engine, text

    moteur = create_engine("sqlite://")
    with moteur.begin() as connexion:
        connexion.execute(
            text(
                "CREATE TABLE agent (id VARCHAR(36) PRIMARY KEY, pseudonyme VARCHAR(40), "
                "role_id SMALLINT, statut VARCHAR(15), cle_publique BLOB)"
            )
        )
    return moteur


def test_ancienne_base_recoit_l_index_unique():
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from app.stockage.database import assurer_cle_publique_unique

    moteur = _ancienne_base()
    insertion = text(
        "INSERT INTO agent (id, pseudonyme, role_id, statut, cle_publique) "
        "VALUES (:id, :p, 2, 'ACTIF', :c)"
    )
    with moteur.begin() as connexion:
        connexion.execute(insertion, {"id": "a", "p": "a", "c": b"1" * 32})
    assurer_cle_publique_unique(moteur)
    assurer_cle_publique_unique(moteur)  # idempotent
    with pytest.raises(IntegrityError), moteur.begin() as connexion:
        connexion.execute(insertion, {"id": "b", "p": "b", "c": b"1" * 32})


def test_ancienne_base_avec_doublons_refusee():
    from sqlalchemy import text

    from app.stockage.database import assurer_cle_publique_unique

    moteur = _ancienne_base()
    with moteur.begin() as connexion:
        for identifiant in ("x", "y"):
            connexion.execute(
                text(
                    "INSERT INTO agent (id, pseudonyme, role_id, statut, cle_publique) "
                    "VALUES (:id, :id, 2, 'ACTIF', :c)"
                ),
                {"id": identifiant, "c": b"2" * 32},
            )
    with pytest.raises(RuntimeError, match="x, y"):
        assurer_cle_publique_unique(moteur)
