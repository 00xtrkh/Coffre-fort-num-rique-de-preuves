import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from sqlalchemy import select, update

from app.main import app
from app.securite.jetons import PORTEE_COMPLETE, PORTEE_CONSULTATION, creer_jeton
from app.stockage.database import (
    Agent,
    DemandeValidation,
    JournalAudit,
    Preuve,
    Role,
    SessionLocal,
    init_db,
)
from app.stockage.fichiers import chiffrer_fichier

ROLE_IDS = {"DEPOSANT": 1, "ENQUETEUR": 2, "ADMINISTRATEUR": 3, "AUDITEUR": 4}


def _agent(role_nom: str, *, statut: str = "ACTIF") -> dict[str, str]:
    init_db()
    with SessionLocal() as db:
        role = db.execute(select(Role).where(Role.nom == role_nom)).scalar_one_or_none()
        if role is None:
            role = Role(id=ROLE_IDS[role_nom], nom=role_nom)
            db.add(role)
            db.flush()
        identifiant = str(uuid4())
        pseudonyme = f"f5-{role_nom.lower()}-{identifiant[:8]}"
        db.add(
            Agent(
                id=identifiant,
                pseudonyme=pseudonyme,
                role_id=role.id,
                statut=statut,
                cle_publique=b"test-public-key",
            )
        )
        db.commit()
    return {"id": identifiant, "pseudonyme": pseudonyme, "role": role_nom}


def _headers(agent: dict[str, str], portee: str = PORTEE_COMPLETE) -> dict[str, str]:
    principal = SimpleNamespace(
        id=agent["id"],
        pseudonyme=agent["pseudonyme"],
        role=SimpleNamespace(nom=agent["role"]),
    )
    return {"Authorization": f"Bearer {creer_jeton(principal, portee=portee)}"}


def test_init_db_provisionne_les_roles_f5_sans_creer_dagents() -> None:
    init_db()
    with SessionLocal() as db:
        roles = {role.nom for role in db.scalars(select(Role))}
        assert {"DEPOSANT", "ENQUETEUR", "ADMINISTRATEUR", "AUDITEUR"} <= roles


def _preuve(demandeur_id: str, nom: str = "evidence.txt", contenu: bytes = b"contenu original") -> str:
    init_db()
    identifiant = str(uuid4())
    chemin, digest, cle, iv, iv_cle = chiffrer_fichier(contenu, identifiant)
    with SessionLocal() as db:
        db.add(
            Preuve(
                id=identifiant,
                nom_fichier=nom,
                depose_par=demandeur_id,
                detenteur_actuel=demandeur_id,
                hash_sha256=digest,
                chemin_fichier_chiffre=chemin,
                cle_enveloppee=cle,
                iv=iv,
                iv_cle=iv_cle,
                statut="INTEGRE",
            )
        )
        db.commit()
    return identifiant


def _demander_transfert(client: TestClient, demandeur: dict[str, str], preuve_id: str, destinataire: dict[str, str]):
    return client.post(
        "/operations-preuves/transferts",
        headers=_headers(demandeur),
        json={
            "preuve_id": preuve_id,
            "destinataire_id": destinataire["id"],
            "motif": "Transmission au service compétent",
        },
    )


def _approuver(client: TestClient, validateur: dict[str, str], demande_id: str):
    return client.post(
        f"/operations-preuves/demandes/{demande_id}/approbation",
        headers=_headers(validateur),
    )


def test_transfert_demande_approbation_execution_et_audit_atomiques() -> None:
    demandeur, destinataire, validateur = (
        _agent("DEPOSANT"),
        _agent("ENQUETEUR"),
        _agent("AUDITEUR"),
    )
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire)
        assert demande.status_code == 201, demande.text
        assert demande.json()["statut"] == "EN_ATTENTE"
        assert demande.json()["demandeur_id"] == demandeur["id"]
        assert demande.json()["expire_a"]

        approuvee = _approuver(client, validateur, demande.json()["id"])
        assert approuvee.status_code == 200, approuvee.text
        assert approuvee.json()["statut"] == "APPROUVEE"

        executee = client.post(
            f"/operations-preuves/demandes/{demande.json()['id']}/executer-transfert",
            headers=_headers(demandeur),
        )
        assert executee.status_code == 200, executee.text
        assert executee.json()["statut"] == "EXECUTEE"
        double = client.post(
            f"/operations-preuves/demandes/{demande.json()['id']}/executer-transfert",
            headers=_headers(demandeur),
        )
        assert double.status_code == 409

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None and preuve.detenteur_actuel == destinataire["id"]
        evenements = list(
            db.scalars(select(JournalAudit).where(JournalAudit.ressource_id == demande.json()["id"]))
        )
        assert {event.action for event in evenements} >= {
            "DEMANDE_TRANSFERT",
            "APPROBATION_TRANSFERT",
            "TRANSFERT_EXECUTE",
        }


@pytest.mark.parametrize("statut", ["SUSPENDU", "EN_ENROLEMENT"])
def test_destinataire_inactif_ou_non_habilite_refuse(statut: str) -> None:
    demandeur = _agent("DEPOSANT")
    destinataire = _agent("ENQUETEUR", statut=statut)
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        response = _demander_transfert(client, demandeur, preuve_id, destinataire)
    assert response.status_code == 422


def test_preuve_absente_non_detenu_autodestinataire_et_identite_falsifiee_refuses() -> None:
    demandeur, tiers, validateur = _agent("DEPOSANT"), _agent("DEPOSANT"), _agent("AUDITEUR")
    preuve_id = _preuve(tiers["id"])
    preuve_propre = _preuve(demandeur["id"])
    with TestClient(app) as client:
        assert _demander_transfert(client, demandeur, str(uuid4()), tiers).status_code == 404
        assert _demander_transfert(client, demandeur, preuve_id, tiers).status_code == 403
        assert _demander_transfert(client, demandeur, preuve_propre, demandeur).status_code == 422

        export = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "export", "demandeur_id": tiers["id"]},
        )
        assert export.status_code == 422


def test_auto_approbation_interdite_refus_et_double_decision() -> None:
    demandeur, destinataire, valideur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        auto = _approuver(client, demandeur, demande["id"])
        assert auto.status_code == 403
        refuse = client.post(
            f"/operations-preuves/demandes/{demande['id']}/refus",
            headers=_headers(valideur),
            json={"motif_refus": "Le motif de transfert ne correspond pas au dossier."},
        )
        assert refuse.status_code == 200
        assert refuse.json()["statut"] == "REFUSEE"
        assert refuse.json()["motif_refus"]
        assert _approuver(client, _agent("ADMINISTRATEUR"), demande["id"]).status_code == 409


def test_session_f8_et_agent_inactif_refuses_sur_les_routes_f5() -> None:
    demandeur, destinataire, validateur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR")
    inactif = _agent("DEPOSANT", statut="SUSPENDU")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        f8 = _headers(demandeur, PORTEE_CONSULTATION)
        assert client.post(
            "/operations-preuves/transferts",
            headers=f8,
            json={"preuve_id": preuve_id, "destinataire_id": destinataire["id"], "motif": "x"},
        ).status_code == 403
        assert client.get("/operations-preuves/tableau-de-bord", headers=f8).status_code == 403
        assert client.get("/operations-preuves/demandes/en-attente", headers=_headers(validateur, PORTEE_CONSULTATION)).status_code == 403
        assert client.get("/operations-preuves/preuves", headers=_headers(inactif)).status_code == 403
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert client.post(
            f"/operations-preuves/demandes/{demande['id']}/approbation",
            headers=_headers(validateur, PORTEE_CONSULTATION),
        ).status_code == 403
        assert client.post(
            f"/operations-preuves/demandes/{demande['id']}/refus",
            headers=_headers(validateur, PORTEE_CONSULTATION),
            json={"motif_refus": "refus"},
        ).status_code == 403
        assert _approuver(client, validateur, demande["id"]).status_code == 200
        assert client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-transfert",
            headers=f8,
        ).status_code == 403

        demande_export = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "test"},
        ).json()
        assert _approuver(client, validateur, demande_export["id"]).status_code == 200
        assert client.post(
            f"/operations-preuves/demandes/{demande_export['id']}/executer-export",
            headers=f8,
        ).status_code == 403


def test_export_exige_approbation_contient_un_rapport_sha256_et_est_unique() -> None:
    demandeur, validateur = _agent("DEPOSANT"), _agent("AUDITEUR")
    contenu = b"contenu original a exporter"
    preuve_id = _preuve(demandeur["id"], nom="preuve.txt", contenu=contenu)
    with TestClient(app) as client:
        demande = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "Transmission au procureur"},
        )
        assert demande.status_code == 201, demande.text
        demande_id = demande.json()["id"]
        avant_approbation = client.post(
            f"/operations-preuves/demandes/{demande_id}/executer-export",
            headers=_headers(demandeur),
        )
        assert avant_approbation.status_code == 409
        assert _approuver(client, validateur, demande_id).status_code == 200
        export = client.post(
            f"/operations-preuves/demandes/{demande_id}/executer-export",
            headers=_headers(demandeur),
        )
        assert export.status_code == 200, export.text
        assert export.headers["content-type"].startswith("application/zip")
        assert export.headers["cache-control"] == "no-store"
        with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
            assert archive.read("preuve/preuve.txt") == contenu
            rapport = json.loads(archive.read("rapport_integrite.json"))
        digest = hashlib.sha256(contenu).hexdigest()
        assert rapport["sha256_attendu"] == digest
        assert rapport["sha256_verifie"] == digest
        assert rapport["integrite"] is True
        second = client.post(
            f"/operations-preuves/demandes/{demande_id}/executer-export",
            headers=_headers(demandeur),
        )
        assert second.status_code == 409

    with SessionLocal() as db:
        assert db.get(DemandeValidation, demande_id).statut == "EXECUTEE"
        assert not list(Path(__import__("os").environ["PROOF_STORAGE_DIR"]).glob("*.zip"))


def test_export_tamper_marque_preuve_suspecte_et_journalise_incident() -> None:
    demandeur, validateur = _agent("DEPOSANT"), _agent("AUDITEUR")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "analyse"},
        ).json()
        assert _approuver(client, validateur, demande["id"]).status_code == 200
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        chiffre = bytearray(chemin.read_bytes())
        chiffre[-1] ^= 1
        chemin.write_bytes(chiffre)

    with TestClient(app) as client:
        response = client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-export",
            headers=_headers(demandeur),
        )
    assert response.status_code == 409
    assert response.json()["detail"] == "ALERTE_INTEGRITE_EXPORT"
    with SessionLocal() as db:
        assert db.get(Preuve, preuve_id).statut == "SUSPECTE"
        assert db.get(DemandeValidation, demande["id"]).statut == "ECHEC"
        incident = db.execute(
            select(JournalAudit).where(
                JournalAudit.ressource_id == demande["id"],
                JournalAudit.action == "ECHEC_INTEGRITE_EXPORT",
            )
        ).scalar_one_or_none()
        assert incident is not None


def test_preuve_modifiee_apres_demande_echoue_sans_transfert_partiel() -> None:
    demandeur, destinataire, tiers, validateur = (
        _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("AUDITEUR")
    )
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert _approuver(client, validateur, demande["id"]).status_code == 200
    with SessionLocal() as db:
        db.execute(update(Preuve).where(Preuve.id == preuve_id).values(detenteur_actuel=tiers["id"]))
        db.commit()
    with TestClient(app) as client:
        response = client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-transfert",
            headers=_headers(demandeur),
        )
    assert response.status_code == 409
    with SessionLocal() as db:
        assert db.get(Preuve, preuve_id).detenteur_actuel == tiers["id"]
        assert db.get(DemandeValidation, demande["id"]).statut == "ECHEC"


def test_expiration_et_acces_a_une_demande_hors_perimetre() -> None:
    demandeur, destinataire, validateur, autre = (
        _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR"), _agent("DEPOSANT")
    )
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        inaccessible = client.get(
            f"/operations-preuves/demandes/{demande['id']}", headers=_headers(autre)
        )
        assert inaccessible.status_code == 404
    with SessionLocal() as db:
        db.execute(
            update(DemandeValidation)
            .where(DemandeValidation.id == demande["id"])
            .values(expire_a=datetime.now(UTC) - timedelta(seconds=1))
        )
        db.commit()
    with TestClient(app) as client:
        expiree = _approuver(client, validateur, demande["id"])
        assert expiree.status_code == 409
    with SessionLocal() as db:
        assert db.get(DemandeValidation, demande["id"]).statut == "EXPIREE"


def test_ancienne_demande_sans_expiration_est_bloquee_et_journalisee() -> None:
    demandeur, destinataire, validateur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR")
    preuve_id = _preuve(demandeur["id"])
    ancienne_id = str(uuid4())
    with SessionLocal() as db:
        db.add(
            DemandeValidation(
                id=ancienne_id,
                preuve_id=preuve_id,
                demandeur_id=demandeur["id"],
                type_demande="TRANSFERT",
                statut="EN_ATTENTE",
                date_demande=datetime.now(UTC) - timedelta(days=30),
            )
        )
        db.commit()
    with TestClient(app) as client:
        execution = client.post(
            f"/operations-preuves/demandes/{ancienne_id}/executer-transfert",
            headers=_headers(demandeur),
        )
        assert execution.status_code == 409
        response = _approuver(client, validateur, ancienne_id)
    assert response.status_code == 409
    with SessionLocal() as db:
        assert db.get(DemandeValidation, ancienne_id).statut == "EXPIREE"
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.ressource_id == ancienne_id,
                JournalAudit.action == "DEMANDE_EXPIREE",
            )
        ) is not None


def test_echec_audit_annule_la_creation_de_demande(monkeypatch: pytest.MonkeyPatch) -> None:
    demandeur, destinataire = _agent("DEPOSANT"), _agent("ENQUETEUR")
    preuve_id = _preuve(demandeur["id"])

    def journal_indisponible(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr("app.stockage.operations_preuves.journaliser", journal_indisponible)
    with TestClient(app) as client:
        response = _demander_transfert(client, demandeur, preuve_id, destinataire)
    assert response.status_code == 503
    with SessionLocal() as db:
        assert db.scalar(
            select(DemandeValidation).where(DemandeValidation.preuve_id == preuve_id)
        ) is None


def test_deux_validateurs_sur_un_etat_stale_ne_peuvent_pas_approuver_deux_fois() -> None:
    demandeur, destinataire, valideur_1, valideur_2 = (
        _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR"), _agent("ADMINISTRATEUR")
    )
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()

    from app.stockage.operations_preuves import valider_demande

    with SessionLocal() as session_1, SessionLocal() as session_2:
        snapshot_1 = session_1.get(DemandeValidation, demande["id"])
        snapshot_2 = session_2.get(DemandeValidation, demande["id"])
        assert snapshot_1 and snapshot_2
        agent_1 = session_1.get(Agent, valideur_1["id"])
        agent_2 = session_2.get(Agent, valideur_2["id"])
        assert agent_1 and agent_2
        assert snapshot_1.statut == snapshot_2.statut == "EN_ATTENTE"
        assert valider_demande(session_1, agent_1, demande["id"], approuver=True).statut == "APPROUVEE"
        with pytest.raises(HTTPException) as erreur:
            valider_demande(session_2, agent_2, demande["id"], approuver=True)
        assert erreur.value.status_code == 409


def test_deux_executions_sur_un_etat_approuve_ne_produisent_qu_un_transfert() -> None:
    demandeur, destinataire, validateur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert _approuver(client, validateur, demande["id"]).status_code == 200

    from app.stockage.operations_preuves import executer_transfert

    with SessionLocal() as session_1, SessionLocal() as session_2:
        snapshot_1 = session_1.get(DemandeValidation, demande["id"])
        snapshot_2 = session_2.get(DemandeValidation, demande["id"])
        assert snapshot_1 and snapshot_2
        agent_1 = session_1.get(Agent, demandeur["id"])
        agent_2 = session_2.get(Agent, demandeur["id"])
        assert agent_1 and agent_2
        assert snapshot_1.statut == snapshot_2.statut == "APPROUVEE"
        assert executer_transfert(session_1, agent_1, demande["id"]).statut == "EXECUTEE"
        with pytest.raises(HTTPException) as erreur:
            executer_transfert(session_2, agent_2, demande["id"])
        assert erreur.value.status_code == 409

    with SessionLocal() as db:
        assert db.get(Preuve, preuve_id).detenteur_actuel == destinataire["id"]
        assert db.get(DemandeValidation, demande["id"]).statut == "EXECUTEE"


def test_echec_audit_annule_le_transfert_et_garde_la_demande_approuvee(monkeypatch: pytest.MonkeyPatch) -> None:
    demandeur, destinataire, validateur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("AUDITEUR")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert _approuver(client, validateur, demande["id"]).status_code == 200

        def journal_indisponible(*args, **kwargs):
            raise RuntimeError("journal indisponible")

        monkeypatch.setattr("app.stockage.operations_preuves.journaliser", journal_indisponible)
        resultat = client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-transfert",
            headers=_headers(demandeur),
        )
    assert resultat.status_code == 503
    with SessionLocal() as db:
        assert db.get(Preuve, preuve_id).detenteur_actuel == demandeur["id"]
        assert db.get(DemandeValidation, demande["id"]).statut == "APPROUVEE"
