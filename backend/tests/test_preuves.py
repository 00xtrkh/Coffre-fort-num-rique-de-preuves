import hashlib
import os
from pathlib import Path
from sqlalchemy import select
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
)
from app.stockage.database import Agent, Dossier, DossierAgent, JournalAudit, Preuve, Role, SessionLocal, init_db

DOSSIER_TEST_ID = "00000000-0000-4000-8000-000000000001"


def _jeton(role: str, portee: str = PORTEE_COMPLETE) -> str:
    agent = SimpleNamespace(
        id=str(uuid4()),
        pseudonyme=f"agent-{role.lower()}-{uuid4()}",
        role=SimpleNamespace(nom=role),
    )
    init_db()
    identifiants_role = {
        "DEPOSANT": 1,
        "ENQUETEUR": 2,
        "ADMINISTRATEUR": 3,
        "AUDITEUR": 4,
    }
    with SessionLocal() as db:
        role_db = db.get(Role, identifiants_role[role])
        if role_db is None:
            role_db = Role(id=identifiants_role[role], nom=role)
            db.add(role_db)
            db.flush()
        db.add(
            Agent(
                id=agent.id,
                pseudonyme=agent.pseudonyme,
                role_id=role_db.id,
                statut="ACTIF",
                cle_publique=os.urandom(32),
            )
        )
        db.flush()
        dossier = db.get(Dossier, DOSSIER_TEST_ID)
        if dossier is None:
            dossier = Dossier(
                id=DOSSIER_TEST_ID,
                reference="DOSSIER-TEST",
                intitule="Périmètre de test isolé",
                statut="ACTIF",
                cree_par=agent.id,
            )
            db.add(dossier)
            db.flush()
        db.add(DossierAgent(dossier_id=dossier.id, agent_id=agent.id, affecte_par=agent.id))
        db.commit()
    return creer_jeton(agent, portee=portee)


def _entetes(role: str, portee: str = PORTEE_COMPLETE) -> dict[str, str]:
    return {"Authorization": f"Bearer {_jeton(role, portee)}"}


def test_depot_chiffre_et_recu() -> None:
    """F3 : le reçu contient le hash du fichier original."""

    contenu = b"preuve de test"
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )

    assert response.status_code == 201
    recu = response.json()
    assert recu["hash_sha256"] == hashlib.sha256(contenu).hexdigest()

    with SessionLocal() as db:
        preuve = db.get(Preuve, recu["id"])
        assert preuve is not None
        fichier_chiffre = Path(preuve.chemin_fichier_chiffre)
        assert fichier_chiffre.exists()
        assert fichier_chiffre.read_bytes() != contenu
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.ressource_id == recu["id"]
                )
            ).scalars()
        )
        assert actions == ["DEPOT_PREUVE"]


def test_depot_refuse_un_role_non_deposant() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("AUDITEUR"),
            files={"fichier": ("preuve.jpg", b"contenu", "image/jpeg")},
        )

    assert response.status_code == 403


def test_depot_refuse_type_vide_et_fichier_trop_volumineux() -> None:
    from app.stockage.depot import MAX_TAILLE_PREUVE

    with TestClient(app) as client:
        type_refuse = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("document.txt", b"not allowed", "text/plain")},
        )
        vide = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("vide.png", b"", "image/png")},
        )
        trop_volumineux = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={
                "fichier": (
                    "grand.jpg",
                    b"x" * (MAX_TAILLE_PREUVE + 1),
                    "image/jpeg",
                )
            },
        )

    assert type_refuse.status_code == 400
    assert vide.status_code == 400
    assert trop_volumineux.status_code == 400


def test_depot_accepte_un_pdf() -> None:
    contenu = b"%PDF-1.4\npreuve de test"
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.pdf", contenu, "application/pdf")},
        )

    assert response.status_code == 201
    assert response.json()["hash_sha256"] == hashlib.sha256(contenu).hexdigest()


def test_depot_interdit_en_session_restreinte() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT", PORTEE_CONSULTATION),
            files={"fichier": ("preuve.jpg", b"contenu", "image/jpeg")},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Portée insuffisante"


def test_liste_des_preuves_est_reservee_aux_roles_de_consultation() -> None:
    contenu = b"preuve de la liste"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("liste.jpg", contenu, "image/jpeg")},
        )
        liste = client.get("/preuves", headers=_entetes("ENQUETEUR"))
        refusee = client.get("/preuves", headers=_entetes("AUDITEUR"))

    assert depot.status_code == 201
    assert liste.status_code == 200
    entree = next(item for item in liste.json() if item["id"] == depot.json()["id"])
    assert entree["nom_fichier"] == "liste.jpg"
    assert entree["statut"] == "INTEGRE"
    assert entree["hash_sha256"] == hashlib.sha256(contenu).hexdigest()
    assert "chemin_fichier_chiffre" not in entree
    assert refusee.status_code == 403


def test_depot_est_annule_si_le_journal_est_indisponible(monkeypatch) -> None:
    from app.api import preuves as api_preuves

    preuve_creee = None
    depot_original = api_preuves.deposer_preuve

    async def capturer_preuve(*args, **kwargs):
        nonlocal preuve_creee
        preuve_creee = await depot_original(*args, **kwargs)
        return preuve_creee

    def journal_indisponible(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(api_preuves, "deposer_preuve", capturer_preuve)
    monkeypatch.setattr(api_preuves, "journaliser", journal_indisponible)

    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", b"preuve", "image/jpeg")},
        )

    assert response.status_code == 503
    assert preuve_creee is not None
    assert not Path(preuve_creee.chemin_fichier_chiffre).exists()
    with SessionLocal() as db:
        assert db.get(Preuve, preuve_creee.id) is None


def test_consultation_ne_renvoie_pas_le_contenu_si_audit_indisponible(
    monkeypatch,
) -> None:
    from app.api import preuves as api_preuves

    contenu = b"preuve avec audit obligatoire"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
    preuve_id = depot.json()["id"]

    def journal_indisponible(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(api_preuves, "journaliser", journal_indisponible)
    with TestClient(app) as client:
        response = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert response.status_code == 503
    assert response.content != contenu
    with SessionLocal() as db:
        assert not list(
            db.execute(
                select(JournalAudit).where(
                    JournalAudit.ressource_id == preuve_id,
                    JournalAudit.action == "CONSULTATION",
                )
            ).scalars()
        )


def test_statut_suspect_est_annule_si_alerte_non_journalisee(monkeypatch) -> None:
    from app.api import preuves as api_preuves

    contenu = b"preuve dont le fichier sera altere"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
    preuve_id = depot.json()["id"]
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        fichier = bytearray(chemin.read_bytes())
        fichier[-1] ^= 1
        chemin.write_bytes(fichier)

    def journal_indisponible(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(api_preuves, "journaliser", journal_indisponible)
    with TestClient(app) as client:
        response = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert response.status_code == 503
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        assert preuve.statut == "INTEGRE"
        assert not list(
            db.execute(
                select(JournalAudit).where(
                    JournalAudit.ressource_id == preuve_id,
                    JournalAudit.action == "ALERTE_INTEGRITE",
                )
            ).scalars()
        )


def test_consultation_verifie_integrite_et_bloque_une_alteration() -> None:
    contenu = b"preuve a consulter"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
        preuve_id = depot.json()["id"]
        consultation = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert consultation.status_code == 200
    assert consultation.content == contenu
    with SessionLocal() as db:
        actions = list(
            db.execute(
                select(JournalAudit.action).where(
                    JournalAudit.ressource_id == preuve_id
                )
            ).scalars()
        )
    assert actions == ["DEPOT_PREUVE", "CONSULTATION"]

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        contenu_chiffre = bytearray(chemin.read_bytes())
        contenu_chiffre[-1] ^= 1
        chemin.write_bytes(contenu_chiffre)

    with TestClient(app) as client:
        alerte = client.get(
            f"/preuves/{preuve_id}", headers=_entetes("ENQUETEUR")
        )

    assert alerte.status_code == 409
    assert alerte.json()["detail"] == "ALERTE_INTEGRITE"
    with SessionLocal() as db:
        alerte_journal = db.execute(
            select(JournalAudit).where(
                JournalAudit.ressource_id == preuve_id,
                JournalAudit.action == "ALERTE_INTEGRITE",
            )
        ).scalar_one()
        assert alerte_journal.signature


def test_consultation_autorisee_en_session_restreinte() -> None:
    contenu = b"preuve consulte en session degradee"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
        preuve_id = depot.json()["id"]
        consultation = client.get(
            f"/preuves/{preuve_id}",
            headers=_entetes("ENQUETEUR", PORTEE_CONSULTATION),
        )

    assert consultation.status_code == 200
    assert consultation.content == contenu


def test_auditeur_et_admin_refuses_en_liste_et_en_consultation() -> None:
    contenu = b"preuve reservee aux roles operationnels"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
        preuve_id = depot.json()["id"]
        for role in ("AUDITEUR", "ADMINISTRATEUR"):
            liste = client.get("/preuves", headers=_entetes(role))
            detail = client.get(
                f"/preuves/{preuve_id}", headers=_entetes(role)
            )
            assert liste.status_code == 403
            assert detail.status_code == 403
            assert detail.json()["detail"] == "Rôle insuffisant"


def test_session_restreinte_consulte_mais_ne_lance_pas_d_operations() -> None:
    contenu = b"preuve consulte en session restreinte"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers=_entetes("DEPOSANT"),
            files={"fichier": ("preuve.jpg", contenu, "image/jpeg")},
        )
        preuve_id = depot.json()["id"]
        for role in ("DEPOSANT", "ENQUETEUR"):
            jeton = _entetes(role, PORTEE_CONSULTATION)
            liste = client.get("/preuves", headers=jeton)
            detail = client.get(f"/preuves/{preuve_id}", headers=jeton)
            assert liste.status_code == 200
            assert any(item["id"] == preuve_id for item in liste.json())
            assert detail.status_code == 200
            assert detail.content == contenu
            operations = client.post(
                "/operations-preuves/transferts",
                headers=jeton,
                json={
                    "preuve_id": preuve_id,
                    "destinataire_id": str(uuid4()),
                    "motif": "tentative dégradée",
                },
            )
            assert operations.status_code == 403
            assert operations.json()["detail"] == "Portée insuffisante"
            export = client.post(
                "/operations-preuves/exports",
                headers=jeton,
                json={"preuve_id": preuve_id, "motif": "tentative dégradée"},
            )
            assert export.status_code == 403
