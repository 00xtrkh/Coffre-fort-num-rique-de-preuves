import hashlib
import io
import json
import os
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.main import app
from app.securite.jetons import PORTEE_COMPLETE, PORTEE_CONSULTATION, creer_jeton
from app.stockage.database import (
    Agent,
    Dossier,
    DossierAgent,
    DemandeValidation,
    JournalAudit,
    Preuve,
    Role,
    SessionLocal,
    init_db,
)
from app.stockage.journal_db import verifier_journal_sql
from app.stockage.journal_service import journaliser as journaliser_reel

ROLE_IDS = {"DEPOSANT": 1, "ENQUETEUR": 2, "ADMINISTRATEUR": 3, "AUDITEUR": 4}
DOSSIER_TEST_ID = "00000000-0000-4000-8000-000000000001"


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
                cle_publique=os.urandom(32),
            )
        )
        db.flush()
        dossier = db.get(Dossier, DOSSIER_TEST_ID)
        if dossier is None:
            dossier = Dossier(
                id=DOSSIER_TEST_ID,
                reference="DOSSIER-F5-TEST",
                intitule="Périmètre F5 de test",
                statut="ACTIF",
                cree_par=identifiant,
            )
            db.add(dossier)
            db.flush()
        db.add(DossierAgent(dossier_id=dossier.id, agent_id=identifiant, affecte_par=identifiant))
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


def _identite(agent_id: str) -> dict[str, str]:
    with SessionLocal() as db:
        agent = db.get(Agent, agent_id)
        assert agent is not None and agent.role is not None
        return {"id": agent.id, "pseudonyme": agent.pseudonyme, "role": agent.role.nom}


def _deposer_par_api(
    client: TestClient,
    deposant: dict[str, str],
    *,
    nom: str,
    contenu: bytes,
) -> str:
    """Crée une preuve par le véritable endpoint F3, jamais directement en base."""
    assert deposant["role"] == "DEPOSANT"
    response = client.post(
        "/preuves",
        headers=_headers(deposant),
        files={"fichier": (nom, contenu, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _preuve(demandeur_id: str, nom: str = "evidence.txt", contenu: bytes = b"contenu original") -> str:
    """Prépare une preuve réelle; les détenteurs enquêteurs l'obtiennent par F5."""
    demandeur = _identite(demandeur_id)
    deposant = demandeur if demandeur["role"] == "DEPOSANT" else _agent("DEPOSANT")
    validateur = _agent("DEPOSANT") if demandeur["role"] == "ENQUETEUR" else None

    with TestClient(app) as client:
        preuve_id = _deposer_par_api(client, deposant, nom=nom, contenu=contenu)
        if demandeur["role"] == "ENQUETEUR":
            demande = _demander_transfert(client, deposant, preuve_id, demandeur)
            assert demande.status_code == 201, demande.text
            demande_json = demande.json()
            approbation = _approuver(client, validateur, demande_json["id"])
            assert approbation.status_code == 200, approbation.text
            execution = client.post(
                f"/operations-preuves/demandes/{demande_json['id']}/executer-transfert",
                headers=_headers(deposant),
            )
            assert execution.status_code == 200, execution.text
    return preuve_id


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


def test_parcours_reel_deposant_transfert_enqueteur_et_retrait_des_droits_ancien_detenteur() -> None:
    deposant, destinataire, validateur = (
        _agent("DEPOSANT"),
        _agent("ENQUETEUR"),
        _agent("ENQUETEUR"),
    )
    contenu = b"preuve deposee par son deposant"
    with TestClient(app) as client:
        preuve_id = _deposer_par_api(
            client, deposant, nom="preuve.pdf", contenu=contenu
        )
        with SessionLocal() as db:
            preuve = db.get(Preuve, preuve_id)
            assert preuve is not None
            assert preuve.depose_par == deposant["id"]
            assert preuve.detenteur_actuel == deposant["id"]

        demande = _demander_transfert(client, deposant, preuve_id, destinataire)
        assert demande.status_code == 201, demande.text
        demande_id = demande.json()["id"]
        with SessionLocal() as db:
            assert db.get(Preuve, preuve_id).detenteur_actuel == deposant["id"]

        approbation = _approuver(client, validateur, demande_id)
        assert approbation.status_code == 200, approbation.text
        execution = client.post(
            f"/operations-preuves/demandes/{demande_id}/executer-transfert",
            headers=_headers(deposant),
        )
        assert execution.status_code == 200, execution.text

        export_ancien_detenteur = client.post(
            "/operations-preuves/exports",
            headers=_headers(deposant),
            json={"preuve_id": preuve_id, "motif": "export après transfert"},
        )
        assert export_ancien_detenteur.status_code == 403

        demande_export_enqueteur = client.post(
            "/operations-preuves/exports",
            headers=_headers(destinataire),
            json={"preuve_id": preuve_id, "motif": "suite de la garde"},
        )
        assert demande_export_enqueteur.status_code == 201, demande_export_enqueteur.text

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        assert preuve.detenteur_actuel == destinataire["id"]
        assert preuve.hash_sha256 == hashlib.sha256(contenu).hexdigest()


def test_parcours_reel_deposant_export_approuve_sans_changer_le_detenteur() -> None:
    deposant, validateur = _agent("DEPOSANT"), _agent("ENQUETEUR")
    contenu = b"preuve exportee par le deposant detenteur"
    with TestClient(app) as client:
        preuve_id = _deposer_par_api(
            client, deposant, nom="preuve-export.pdf", contenu=contenu
        )
        demande_response = client.post(
            "/operations-preuves/exports",
            headers=_headers(deposant),
            json={"preuve_id": preuve_id, "motif": "export pour transmission"},
        )
        assert demande_response.status_code == 201, demande_response.text
        demande = demande_response.json()
        assert demande["demandeur_id"] == deposant["id"]
        assert _approuver(client, validateur, demande["id"]).status_code == 200

        export = client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-export",
            headers=_headers(deposant),
        )
        assert export.status_code == 200, export.text
        with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
            assert archive.read("preuve/preuve-export.pdf") == contenu
            rapport = json.loads(archive.read("rapport_integrite.json"))
            assert rapport["sha256_attendu"] == hashlib.sha256(contenu).hexdigest()
            assert rapport["sha256_verifie"] == rapport["sha256_attendu"]
            assert rapport["integrite"] is True

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        assert preuve.detenteur_actuel == deposant["id"]
        assert db.get(DemandeValidation, demande["id"]).statut == "EXECUTEE"


def test_deux_demandes_approuvees_ne_peuvent_pas_transferer_deux_fois_la_meme_preuve() -> None:
    deposant = _agent("DEPOSANT")
    destinataires = (_agent("ENQUETEUR"), _agent("ENQUETEUR"))
    validateurs = (_agent("DEPOSANT"), _agent("ENQUETEUR"))
    with TestClient(app) as client:
        preuve_id = _deposer_par_api(
            client, deposant, nom="preuve-concurrente.pdf", contenu=b"garde exclusive"
        )
        demandes = []
        for destinataire, validateur in zip(destinataires, validateurs):
            response = _demander_transfert(client, deposant, preuve_id, destinataire)
            assert response.status_code == 201, response.text
            demande = response.json()
            assert _approuver(client, validateur, demande["id"]).status_code == 200
            demandes.append(demande)

        premier = client.post(
            f"/operations-preuves/demandes/{demandes[0]['id']}/executer-transfert",
            headers=_headers(deposant),
        )
        second = client.post(
            f"/operations-preuves/demandes/{demandes[1]['id']}/executer-transfert",
            headers=_headers(deposant),
        )
        assert premier.status_code == 200, premier.text
        assert second.status_code == 409

    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        assert preuve.detenteur_actuel == destinataires[0]["id"]
        assert db.get(DemandeValidation, demandes[0]["id"]).statut == "EXECUTEE"
        assert db.get(DemandeValidation, demandes[1]["id"]).statut == "ECHEC"


def test_un_enqueteur_non_detenteur_et_une_portee_consultation_ne_peuvent_pas_demander() -> None:
    deposant, enqueteur = _agent("DEPOSANT"), _agent("ENQUETEUR")
    destinataire = _agent("ENQUETEUR")
    with TestClient(app) as client:
        preuve_id = _deposer_par_api(
            client, deposant, nom="preuve-non-detenteur.pdf", contenu=b"contenu"
        )
        assert _demander_transfert(client, enqueteur, preuve_id, destinataire).status_code == 403
        export = client.post(
            "/operations-preuves/exports",
            headers=_headers(enqueteur),
            json={"preuve_id": preuve_id, "motif": "sans détention"},
        )
        assert export.status_code == 403

        for detenteur in (deposant, enqueteur):
            headers = _headers(detenteur, PORTEE_CONSULTATION)
            transfert = client.post(
                "/operations-preuves/transferts",
                headers=headers,
                json={
                    "preuve_id": preuve_id,
                    "destinataire_id": destinataire["id"],
                    "motif": "portée insuffisante",
                },
            )
            export_consultation = client.post(
                "/operations-preuves/exports",
                headers=headers,
                json={"preuve_id": preuve_id, "motif": "portée insuffisante"},
            )
            assert transfert.status_code == 403
            assert export_consultation.status_code == 403


def test_transfert_demande_approbation_execution_et_audit_atomiques() -> None:
    demandeur, destinataire, validateur = (
        _agent("ENQUETEUR"),
        _agent("DEPOSANT"),
        _agent("DEPOSANT"),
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
            db.scalars(
                select(JournalAudit).where(
                    JournalAudit.ressource_id.in_((preuve_id, demande.json()["id"]))
                )
            )
        )
        assert {
            (event.action, event.ressource_id) for event in evenements
        } >= {
            ("DEMANDE_TRANSFERT", demande.json()["id"]),
            ("APPROBATION_TRANSFERT", demande.json()["id"]),
            ("INTEGRITE_TRANSFERT_OK", preuve_id),
            ("TRANSFERT_EXECUTE", demande.json()["id"]),
        }


@pytest.mark.parametrize("statut", ["SUSPENDU", "EN_ENROLEMENT"])
def test_destinataire_inactif_ou_non_habilite_refuse(statut: str) -> None:
    demandeur = _agent("ENQUETEUR")
    destinataire = _agent("ENQUETEUR", statut=statut)
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        response = _demander_transfert(client, demandeur, preuve_id, destinataire)
    assert response.status_code == 422


def test_preuve_absente_non_detenu_autodestinataire_et_identite_falsifiee_refuses() -> None:
    demandeur, tiers = _agent("ENQUETEUR"), _agent("DEPOSANT")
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
    demandeur, destinataire, valideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
        assert _approuver(client, _agent("ADMINISTRATEUR"), demande["id"]).status_code == 403


def test_session_f8_et_agent_inactif_refuses_sur_les_routes_f5() -> None:
    demandeur, destinataire, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
    demandeur, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT")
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
    demandeur, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT")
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
        _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
        _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
    demandeur, _destinataire, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
        _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT"), _agent("ENQUETEUR")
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
    demandeur, destinataire, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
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
    demandeur, destinataire, validateur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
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


@pytest.mark.parametrize("role", ["AUDITEUR", "ADMINISTRATEUR"])
def test_auditeur_et_admin_ne_peuvent_pas_demander_transfert_ou_export(role: str) -> None:
    demandeur, deposant, destinataire = (
        _agent(role),
        _agent("DEPOSANT"),
        _agent("ENQUETEUR"),
    )
    preuve_id = _preuve(deposant["id"])
    with TestClient(app) as client:
        assert _demander_transfert(client, demandeur, preuve_id, destinataire).status_code == 403
        export = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "export"},
        )
        assert export.status_code == 403
    with SessionLocal() as db:
        assert db.scalar(
            select(DemandeValidation).where(DemandeValidation.preuve_id == preuve_id)
        ) is None


@pytest.mark.parametrize("role", ["DEPOSANT", "ENQUETEUR"])
@pytest.mark.parametrize("decision", ["APPROUVER", "REFUSER"])
def test_deposant_et_enqueteur_peuvent_decider_si_distincts(role: str, decision: str) -> None:
    demandeur = _agent("ENQUETEUR")
    destinataire = _agent("DEPOSANT")
    decideur = _agent(role)
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        if decision == "APPROUVER":
            resultat = _approuver(client, decideur, demande["id"])
            assert resultat.status_code == 200, resultat.text
            assert resultat.json()["statut"] == "APPROUVEE"
        else:
            resultat = client.post(
                f"/operations-preuves/demandes/{demande['id']}/refus",
                headers=_headers(decideur),
                json={"motif_refus": "Décision métier de test"},
            )
            assert resultat.status_code == 200, resultat.text
            assert resultat.json()["statut"] == "REFUSEE"
        with SessionLocal() as db:
            assert db.get(Preuve, preuve_id).detenteur_actuel == demandeur["id"]


@pytest.mark.parametrize("role", ["AUDITEUR", "ADMINISTRATEUR"])
def test_auditeur_et_admin_conservent_la_lecture_mais_ne_decident_plus(role: str) -> None:
    demandeur, destinataire, lecteur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent(role)
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert client.get(
            "/operations-preuves/demandes/en-attente", headers=_headers(lecteur)
        ).status_code == 200
        assert _approuver(client, lecteur, demande["id"]).status_code == 403
        refus = client.post(
            f"/operations-preuves/demandes/{demande['id']}/refus",
            headers=_headers(lecteur),
            json={"motif_refus": "refus"},
        )
        assert refus.status_code == 403
    with SessionLocal() as db:
        assert db.get(DemandeValidation, demande["id"]).statut == "EN_ATTENTE"


def test_services_f5_reverifient_les_roles_etats_en_base() -> None:
    demandeur, destinataire, decideur, auditeur = (
        _agent("ENQUETEUR"),
        _agent("DEPOSANT"),
        _agent("DEPOSANT"),
        _agent("AUDITEUR"),
    )
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        transfert = _preparer_transfert_approuve(
            client, demandeur, destinataire, preuve_id, decideur
        )
        export_response = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "export de test"},
        )
        assert export_response.status_code == 201, export_response.text
        export = export_response.json()
        assert _approuver(client, decideur, export["id"]).status_code == 200
        attente_response = client.post(
            "/operations-preuves/exports",
            headers=_headers(demandeur),
            json={"preuve_id": preuve_id, "motif": "demande encore en attente"},
        )
        assert attente_response.status_code == 201, attente_response.text

    from app.stockage.operations_preuves import (
        creer_demande,
        executer_export,
        executer_transfert,
        valider_demande,
    )

    with SessionLocal() as db:
        acteur_interdit = db.get(Agent, auditeur["id"])
        acteur_demandeur = db.get(Agent, demandeur["id"])
        acteur_decideur = db.get(Agent, decideur["id"])
        assert acteur_interdit is not None
        assert acteur_demandeur is not None and acteur_decideur is not None
        operations_interdites = (
            lambda: creer_demande(
                db,
                acteur_interdit,
                preuve_id=preuve_id,
                type_demande="EXPORT",
                motif="appel direct",
            ),
            lambda: valider_demande(db, acteur_interdit, attente_response.json()["id"], approuver=True),
            lambda: executer_transfert(db, acteur_interdit, transfert["id"]),
            lambda: executer_export(db, acteur_interdit, export["id"]),
        )
        for operation in operations_interdites:
            with pytest.raises(HTTPException) as erreur:
                operation()
            assert erreur.value.status_code == 403
        with pytest.raises(HTTPException) as erreur:
            creer_demande(
                db,
                acteur_demandeur,
                preuve_id=preuve_id,
                type_demande="INCONNU",
                motif="appel direct",
            )
        assert erreur.value.status_code == 422
        with pytest.raises(HTTPException) as erreur:
            valider_demande(
                db,
                acteur_decideur,
                attente_response.json()["id"],
                approuver=False,
            )
        assert erreur.value.status_code == 422
        assert db.get(DemandeValidation, transfert["id"]).statut == "APPROUVEE"
        assert db.get(DemandeValidation, export["id"]).statut == "APPROUVEE"
        assert db.get(DemandeValidation, attente_response.json()["id"]).statut == "EN_ATTENTE"


def test_transfert_verifie_le_fichier_reel_et_journalise_succes() -> None:
    demandeur, destinataire, decideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
    contenu = b"preuve dont le contenu sera verifie avant le transfert"
    preuve_id = _preuve(demandeur["id"], contenu=contenu)
    with TestClient(app) as client:
        demande = _demander_transfert(client, demandeur, preuve_id, destinataire).json()
        assert _approuver(client, decideur, demande["id"]).status_code == 200
        response = client.post(
            f"/operations-preuves/demandes/{demande['id']}/executer-transfert",
            headers=_headers(demandeur),
        )
        assert response.status_code == 200, response.text
        assert response.json()["statut"] == "EXECUTEE"
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        assert preuve.hash_sha256 == hashlib.sha256(contenu).hexdigest()
        assert preuve.detenteur_actuel == destinataire["id"]
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "INTEGRITE_TRANSFERT_OK",
                JournalAudit.ressource_id == preuve_id,
            )
        ) is not None
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "TRANSFERT_EXECUTE",
                JournalAudit.ressource_id == demande["id"],
            )
        ) is not None
        assert verifier_journal_sql(db).valide


def _preparer_transfert_approuve(client: TestClient, demandeur, destinataire, preuve_id: str, decideur) -> dict:
    demande_response = _demander_transfert(client, demandeur, preuve_id, destinataire)
    assert demande_response.status_code == 201, demande_response.text
    demande = demande_response.json()
    approbation = _approuver(client, decideur, demande["id"])
    assert approbation.status_code == 200, approbation.text
    return demande


def _executer_transfert(client: TestClient, demandeur, demande: dict):
    return client.post(
        f"/operations-preuves/demandes/{demande['id']}/executer-transfert",
        headers=_headers(demandeur),
    )


def _assert_transfert_integrite_bloque(preuve_id: str, demande_id: str, demandeur, destinataire) -> None:
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        demande = db.get(DemandeValidation, demande_id)
        assert preuve is not None and preuve.statut == "SUSPECTE"
        assert preuve.detenteur_actuel == demandeur["id"]
        assert demande is not None and demande.statut == "ECHEC"
        assert demande.date_execution is not None
        assert "hash" in (demande.motif_echec or "").lower() or "fichier" in (demande.motif_echec or "").lower()
        assert preuve.detenteur_actuel != destinataire["id"]
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "ALERTE_INTEGRITE_TRANSFERT",
                JournalAudit.ressource_id == preuve_id,
            )
        ) is not None
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "ECHEC_INTEGRITE_TRANSFERT",
                JournalAudit.ressource_id == demande_id,
            )
        ) is not None
        assert not db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "TRANSFERT_EXECUTE",
                JournalAudit.ressource_id == demande_id,
            )
        )
        assert verifier_journal_sql(db).valide


def test_transfert_bloque_si_le_fichier_a_ete_altere() -> None:
    demandeur, destinataire, decideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _preparer_transfert_approuve(client, demandeur, destinataire, preuve_id, decideur)
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        chiffre = bytearray(chemin.read_bytes())
        chiffre[-1] ^= 1
        chemin.write_bytes(chiffre)
    with TestClient(app) as client:
        response = _executer_transfert(client, demandeur, demande)
    assert response.status_code == 409
    assert response.json()["detail"] == "ALERTE_INTEGRITE_TRANSFERT"
    _assert_transfert_integrite_bloque(preuve_id, demande["id"], demandeur, destinataire)


@pytest.mark.parametrize("hash_reference", ["", "z" * 64])
def test_transfert_bloque_si_hash_initial_absent_ou_invalide(hash_reference: str) -> None:
    demandeur, destinataire, decideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _preparer_transfert_approuve(client, demandeur, destinataire, preuve_id, decideur)
    with SessionLocal() as db:
        db.execute(update(Preuve).where(Preuve.id == preuve_id).values(hash_sha256=hash_reference))
        db.commit()
    with TestClient(app) as client:
        response = _executer_transfert(client, demandeur, demande)
    assert response.status_code == 409
    assert response.json()["detail"] == "ALERTE_INTEGRITE_TRANSFERT"
    _assert_transfert_integrite_bloque(preuve_id, demande["id"], demandeur, destinataire)
    with SessionLocal() as db:
        # Une vérification en échec ne remplace pas le hash de référence.
        assert db.get(Preuve, preuve_id).hash_sha256 == hash_reference


def test_transfert_bloque_si_le_fichier_stocke_est_absent() -> None:
    demandeur, destinataire, decideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _preparer_transfert_approuve(client, demandeur, destinataire, preuve_id, decideur)
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        Path(preuve.chemin_fichier_chiffre).unlink()
    with TestClient(app) as client:
        response = _executer_transfert(client, demandeur, demande)
    assert response.status_code == 409
    assert response.json()["detail"] == "ALERTE_INTEGRITE_TRANSFERT"
    _assert_transfert_integrite_bloque(preuve_id, demande["id"], demandeur, destinataire)


@pytest.mark.skipif(os.name == "nt", reason="Les permissions POSIX ne sont pas appliquées sous Windows")
def test_transfert_bloque_si_le_fichier_stocke_est_illisible() -> None:
    demandeur, destinataire, decideur = _agent("ENQUETEUR"), _agent("DEPOSANT"), _agent("DEPOSANT")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _preparer_transfert_approuve(client, demandeur, destinataire, preuve_id, decideur)
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None
        chemin = Path(preuve.chemin_fichier_chiffre)
        chemin.chmod(0)
    try:
        with TestClient(app) as client:
            response = _executer_transfert(client, demandeur, demande)
    finally:
        chemin.chmod(0o600)
    assert response.status_code == 409
    assert response.json()["detail"] == "ALERTE_INTEGRITE_TRANSFERT"
    _assert_transfert_integrite_bloque(preuve_id, demande["id"], demandeur, destinataire)


def test_echec_du_second_evenement_audit_annule_les_deux_entrees_et_le_transfert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    demandeur, destinataire, decideur = _agent("DEPOSANT"), _agent("ENQUETEUR"), _agent("ENQUETEUR")
    preuve_id = _preuve(demandeur["id"])
    with TestClient(app) as client:
        demande = _preparer_transfert_approuve(client, demandeur, destinataire, preuve_id, decideur)

        def journaliser_echec_second_evenement(db, agent, action, ressource_id=None, *, commit=True):
            if action == "TRANSFERT_EXECUTE":
                raise RuntimeError("Échec du deuxième événement")
            journaliser_reel(db, agent, action, ressource_id, commit=commit)

        monkeypatch.setattr(
            "app.stockage.operations_preuves.journaliser", journaliser_echec_second_evenement
        )
        response = _executer_transfert(client, demandeur, demande)
    assert response.status_code == 503
    with SessionLocal() as db:
        preuve = db.get(Preuve, preuve_id)
        assert preuve is not None and preuve.detenteur_actuel == demandeur["id"]
        assert db.get(DemandeValidation, demande["id"]).statut == "APPROUVEE"
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "INTEGRITE_TRANSFERT_OK",
                JournalAudit.ressource_id == preuve_id,
            )
        ) is None
        assert db.scalar(
            select(JournalAudit).where(
                JournalAudit.action == "TRANSFERT_EXECUTE",
                JournalAudit.ressource_id == demande["id"],
            )
        ) is None
        assert verifier_journal_sql(db).valide
