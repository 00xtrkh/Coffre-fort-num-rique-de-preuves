import hashlib
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.stockage.database import Preuve, SessionLocal


def test_depot_chiffre_et_recu() -> None:
    """F3 : le reçu contient le hash du fichier original."""

    contenu = b"preuve de test"
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers={"X-Role": "DEPOSANT"},
            files={"fichier": ("preuve.txt", contenu, "text/plain")},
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


def test_depot_refuse_un_role_non_deposant() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/preuves",
            headers={"X-Role": "AUDITEUR"},
            files={"fichier": ("preuve.txt", b"contenu", "text/plain")},
        )

    assert response.status_code == 403


def test_consultation_verifie_integrite_et_bloque_une_alteration() -> None:
    contenu = b"preuve a consulter"
    with TestClient(app) as client:
        depot = client.post(
            "/preuves",
            headers={"X-Role": "DEPOSANT"},
            files={"fichier": ("preuve.txt", contenu, "text/plain")},
        )
        preuve_id = depot.json()["id"]
        consultation = client.get(
            f"/preuves/{preuve_id}", headers={"X-Role": "ENQUETEUR"}
        )

    assert consultation.status_code == 200
    assert consultation.content == contenu

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        contenu_chiffre = bytearray(chemin.read_bytes())
        contenu_chiffre[-1] ^= 1
        chemin.write_bytes(contenu_chiffre)

    with TestClient(app) as client:
        alerte = client.get(
            f"/preuves/{preuve_id}", headers={"X-Role": "ENQUETEUR"}
        )

    assert alerte.status_code == 409
    assert alerte.json()["detail"] == "ALERTE_INTEGRITE"
