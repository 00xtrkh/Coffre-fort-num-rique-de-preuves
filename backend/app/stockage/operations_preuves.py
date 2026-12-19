"""Services transactionnels de transfert et d'export F5."""

import hashlib
import io
import json
import os
import re
import uuid
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .database import Agent, DossierAgent, DemandeValidation, Preuve
from .dossier_service import est_membre_dossier, exiger_membre_dossier
from .depot import consulter_preuve
from .fichiers import FichierPreuveError
from .journal_service import journaliser

ROLES_OPERATION = ("DEPOSANT", "ENQUETEUR")
# Les droits de demande et d'exécution sont distincts.
# Tout détenteur actif peut demander une opération sur sa preuve, quel que soit
# son rôle opérationnel. La vérification du détenteur reste faite en base.
ROLES_DEMANDE = ROLES_OPERATION
# La nouvelle règle F5 autorise ces rôles à prendre une décision.
ROLES_DECISION = ("DEPOSANT", "ENQUETEUR")
# Ces rôles conservent uniquement les droits de consultation globale déjà présents.
ROLES_CONSULTATION_GLOBALE = ("AUDITEUR", "ADMINISTRATEUR")


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _utc(valeur: datetime | None) -> datetime | None:
    if valeur is None:
        return None
    return valeur.replace(tzinfo=UTC) if valeur.tzinfo is None else valeur.astimezone(UTC)


def _agent_en_base_autorise(db: Session, agent_id: str, roles: tuple[str, ...]) -> Agent:
    """Recharge l'acteur afin que les services F5 ne dépendent pas du seul appelant API."""
    agent = db.get(Agent, agent_id)
    if (
        agent is None
        or agent.statut != "ACTIF"
        or agent.role is None
        or agent.role.nom not in roles
        or (
            agent.date_fin_habilitation is not None
            and agent.date_fin_habilitation < date.today()
        )
    ):
        raise HTTPException(status_code=403, detail="Agent inactif ou rôle non autorisé")
    return agent


def _ttl() -> int:
    try:
        valeur = int(os.getenv("F5_DEMANDE_TTL_SECONDES", "86400"))
    except ValueError as exc:
        raise RuntimeError("F5_DEMANDE_TTL_SECONDES doit être un entier") from exc
    if not 60 <= valeur <= 604800:
        raise RuntimeError("F5_DEMANDE_TTL_SECONDES doit être compris entre 60 et 604800")
    return valeur


def agent_autorise(db: Session, claims: dict, roles: tuple[str, ...]) -> Agent:
    """Recoupe le rôle du JWT avec l'état courant de l'agent en base."""
    agent = _agent_en_base_autorise(db, claims.get("sub"), roles)
    if claims.get("role") != agent.role.nom:
        raise HTTPException(status_code=403, detail="Agent inactif ou rôle non autorisé")
    return agent


def _commit_avec_audits(
    db: Session,
    agent: Agent,
    evenements: tuple[tuple[str, str], ...],
) -> None:
    try:
        for action, ressource_id in evenements:
            journaliser(db, agent, action, ressource_id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Opération annulée : le journal d'audit est indisponible",
        ) from exc


def _commit_avec_audit(
    db: Session, agent: Agent, action: str, ressource_id: str
) -> None:
    _commit_avec_audits(db, agent, ((action, ressource_id),))


def _evenement(type_demande: str, operation: str) -> str:
    suffixe = "TRANSFERT" if type_demande == "TRANSFERT" else "EXPORT"
    return f"{operation}_{suffixe}"


def _preuve(db: Session, preuve_id: str) -> Preuve:
    preuve = db.get(Preuve, preuve_id)
    if preuve is None:
        raise HTTPException(status_code=404, detail="Preuve introuvable")
    return preuve


def _destinataire(db: Session, agent_id: str, demandeur_id: str, dossier_id: str) -> Agent:
    if agent_id == demandeur_id:
        raise HTTPException(status_code=422, detail="Le destinataire doit être un autre agent")
    agent = db.get(Agent, agent_id)
    if (
        agent is None
        or agent.statut != "ACTIF"
        or agent.role is None
        or agent.role.nom not in ROLES_OPERATION
        or (
            agent.date_fin_habilitation is not None
            and agent.date_fin_habilitation < date.today()
        )
        or not est_membre_dossier(db, dossier_id, agent_id)
    ):
        raise HTTPException(status_code=422, detail="Destinataire inexistant ou non autorisé dans ce dossier")
    return agent


def creer_demande(
    db: Session,
    agent: Agent,
    *,
    preuve_id: str,
    type_demande: str,
    motif: str,
    destinataire_id: str | None = None,
) -> DemandeValidation:
    agent = _agent_en_base_autorise(db, agent.id, ROLES_DEMANDE)
    if type_demande not in ("TRANSFERT", "EXPORT"):
        raise HTTPException(status_code=422, detail="Type de demande F5 invalide")
    if not isinstance(motif, str) or not motif.strip():
        raise HTTPException(status_code=422, detail="Le motif de la demande est obligatoire")
    preuve = _preuve(db, preuve_id)
    if preuve.dossier_id is None or not est_membre_dossier(db, preuve.dossier_id, agent.id):
        raise HTTPException(status_code=404, detail="Preuve introuvable")
    if preuve.detenteur_actuel != agent.id:
        raise HTTPException(status_code=403, detail="Seul le détenteur actuel peut demander l'opération")
    if preuve.statut != "INTEGRE":
        raise HTTPException(status_code=409, detail="La preuve n'est pas disponible pour cette opération")
    if type_demande == "TRANSFERT":
        if not destinataire_id:
            raise HTTPException(status_code=422, detail="Destinataire obligatoire pour un transfert")
        _destinataire(db, destinataire_id, agent.id, preuve.dossier_id)
    elif destinataire_id is not None:
        raise HTTPException(status_code=422, detail="Un export ne comporte pas de destinataire")

    maintenant = _maintenant()
    demande = DemandeValidation(
        id=str(uuid.uuid4()),
        preuve_id=preuve.id,
        demandeur_id=agent.id,
        destinataire_id=destinataire_id,
        type_demande=type_demande,
        statut="EN_ATTENTE",
        date_demande=maintenant,
        expire_a=maintenant + timedelta(seconds=_ttl()),
        motif=motif.strip(),
    )
    db.add(demande)
    db.flush()
    _commit_avec_audit(db, agent, _evenement(type_demande, "DEMANDE"), demande.id)
    db.refresh(demande)
    return demande


def _demande(db: Session, demande_id: str) -> DemandeValidation:
    demande = db.get(DemandeValidation, demande_id)
    if demande is None:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    return demande


def _apres_expiration(db: Session, demande: DemandeValidation, agent: Agent) -> bool:
    expiration = _utc(demande.expire_a)
    maintenant = _maintenant()
    if expiration is not None and expiration > maintenant:
        return False
    resultat = db.execute(
        update(DemandeValidation)
        .where(
            DemandeValidation.id == demande.id,
            DemandeValidation.statut.in_(("EN_ATTENTE", "APPROUVEE")),
            or_(DemandeValidation.expire_a.is_(None), DemandeValidation.expire_a <= maintenant),
        )
        .values(statut="EXPIREE")
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount == 1:
        _commit_avec_audit(db, agent, "DEMANDE_EXPIREE", demande.id)
    else:
        db.rollback()
    return True


def valider_demande(
    db: Session,
    validateur: Agent,
    demande_id: str,
    *,
    approuver: bool,
    motif_refus: str | None = None,
) -> DemandeValidation:
    validateur = _agent_en_base_autorise(db, validateur.id, ROLES_DECISION)
    if not approuver and (not isinstance(motif_refus, str) or not motif_refus.strip()):
        raise HTTPException(status_code=422, detail="Le motif du refus est obligatoire")
    if motif_refus is not None:
        motif_refus = motif_refus.strip()
    demande = _demande(db, demande_id)
    preuve = _preuve(db, demande.preuve_id)
    if preuve.dossier_id is None or not est_membre_dossier(db, preuve.dossier_id, validateur.id):
        raise HTTPException(status_code=404, detail="Demande introuvable")
    if demande.demandeur_id == validateur.id:
        raise HTTPException(status_code=403, detail="L'auto-approbation est interdite")
    if demande.statut != "EN_ATTENTE":
        raise HTTPException(status_code=409, detail="La demande n'est plus en attente")
    if _apres_expiration(db, demande, validateur):
        raise HTTPException(status_code=409, detail="La demande a expiré")

    maintenant = _maintenant()
    resultat = db.execute(
        update(DemandeValidation)
        .where(
            DemandeValidation.id == demande.id,
            DemandeValidation.statut == "EN_ATTENTE",
            DemandeValidation.expire_a > maintenant,
        )
        .values(
            statut="APPROUVEE" if approuver else "REFUSEE",
            validateur_id=validateur.id,
            date_approbation=maintenant if approuver else None,
            motif_refus=None if approuver else motif_refus,
        )
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="La demande a déjà été traitée ou a expiré")
    action = _evenement(demande.type_demande, "APPROBATION" if approuver else "REFUS")
    _commit_avec_audit(db, validateur, action, demande.id)
    db.expire_all()
    return _demande(db, demande.id)


def _demande_a_executer(
    db: Session, agent: Agent, demande_id: str, type_demande: str
) -> DemandeValidation:
    demande = _demande(db, demande_id)
    preuve = _preuve(db, demande.preuve_id)
    if preuve.dossier_id is None or not est_membre_dossier(db, preuve.dossier_id, agent.id):
        raise HTTPException(status_code=404, detail="Demande introuvable")
    if demande.demandeur_id != agent.id:
        raise HTTPException(status_code=403, detail="Seul le demandeur peut exécuter l'opération")
    if demande.type_demande != type_demande:
        raise HTTPException(status_code=409, detail="Type de demande incompatible")
    if demande.statut in ("EN_ATTENTE", "APPROUVEE") and _apres_expiration(
        db, demande, agent
    ):
        raise HTTPException(status_code=409, detail="La demande a expiré")
    if demande.statut != "APPROUVEE":
        raise HTTPException(status_code=409, detail="Une approbation est nécessaire avant l'exécution")
    return demande


def _marquer_echec(
    db: Session,
    demande: DemandeValidation,
    agent: Agent,
    action: str,
    motif: str,
    *,
    evenements_supplementaires: tuple[tuple[str, str], ...] = (),
) -> None:
    resultat = db.execute(
        update(DemandeValidation)
        .where(DemandeValidation.id == demande.id, DemandeValidation.statut == "APPROUVEE")
        .values(statut="ECHEC", motif_echec=motif, date_execution=_maintenant())
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="La demande a déjà été exécutée")
    _commit_avec_audits(
        db,
        agent,
        (*evenements_supplementaires, (action, demande.id)),
    )


def _marquer_echec_integrite_transfert(
    db: Session,
    preuve: Preuve,
    demande: DemandeValidation,
    agent: Agent,
    motif: str,
) -> None:
    """Annule la transition encore non commitée et journalise l'alerte F6."""
    resultat_preuve = db.execute(
        update(Preuve)
        .where(
            Preuve.id == preuve.id,
            Preuve.detenteur_actuel == demande.destinataire_id,
        )
        .values(detenteur_actuel=demande.demandeur_id, statut="SUSPECTE")
        .execution_options(synchronize_session=False)
    )
    resultat_demande = db.execute(
        update(DemandeValidation)
        .where(
            DemandeValidation.id == demande.id,
            DemandeValidation.statut == "EXECUTEE",
        )
        .values(statut="ECHEC", motif_echec=motif)
        .execution_options(synchronize_session=False)
    )
    if resultat_preuve.rowcount != 1 or resultat_demande.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="La demande a déjà été traitée")
    _commit_avec_audits(
        db,
        agent,
        (
            ("ALERTE_INTEGRITE_TRANSFERT", preuve.id),
            ("ECHEC_INTEGRITE_TRANSFERT", demande.id),
        ),
    )


def executer_transfert(db: Session, agent: Agent, demande_id: str) -> DemandeValidation:
    agent = _agent_en_base_autorise(db, agent.id, ROLES_OPERATION)
    demande = _demande_a_executer(db, agent, demande_id, "TRANSFERT")
    preuve = db.execute(
        select(Preuve)
        .where(Preuve.id == demande.preuve_id)
        .with_for_update()
    ).scalar_one_or_none()
    destinataire = db.get(Agent, demande.destinataire_id) if demande.destinataire_id else None
    raison_echec = None
    if preuve is None:
        raison_echec = "Preuve introuvable à l'exécution"
    elif preuve.statut != "INTEGRE":
        raison_echec = "Statut de preuve incompatible"
    elif preuve.detenteur_actuel != demande.demandeur_id:
        raison_echec = "Le détenteur a changé depuis la demande"
    elif (
        destinataire is None
        or destinataire.statut != "ACTIF"
        or destinataire.role is None
        or destinataire.role.nom not in ROLES_OPERATION
        or (
            destinataire.date_fin_habilitation is not None
            and destinataire.date_fin_habilitation < date.today()
        )
        or preuve is None
        or preuve.dossier_id is None
        or not est_membre_dossier(db, preuve.dossier_id, destinataire.id)
    ):
        raison_echec = "Destinataire devenu inactif ou non autorisé dans le dossier"

    if raison_echec:
        _marquer_echec(db, demande, agent, "ECHEC_TRANSFERT", raison_echec)
        raise HTTPException(status_code=409, detail=raison_echec)

    # La transition du détenteur est conditionnelle: deux demandes approuvées
    # sur la même preuve ne peuvent réussir toutes les deux.
    resultat_preuve = db.execute(
        update(Preuve)
        .where(
            Preuve.id == preuve.id,
            Preuve.detenteur_actuel == demande.demandeur_id,
            Preuve.statut == "INTEGRE",
        )
        .values(detenteur_actuel=demande.destinataire_id)
        .execution_options(synchronize_session=False)
    )
    if resultat_preuve.rowcount != 1:
        _marquer_echec(
            db,
            demande,
            agent,
            "ECHEC_TRANSFERT",
            "Le détenteur a changé depuis la demande",
        )
        raise HTTPException(status_code=409, detail="Le détenteur a changé depuis la demande")

    resultat_demande = db.execute(
        update(DemandeValidation)
        .where(
            DemandeValidation.id == demande.id,
            DemandeValidation.statut == "APPROUVEE",
            DemandeValidation.expire_a > _maintenant(),
        )
        .values(statut="EXECUTEE", date_execution=_maintenant())
        .execution_options(synchronize_session=False)
    )
    if resultat_demande.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="La demande a déjà été exécutée")

    # Vérifier après avoir préparé les UPDATE non commités minimise la fenêtre
    # entre le contrôle du fichier mutable et le commit SQL de la garde.
    # Aucun autre client ne voit la transition avant le commit.
    hash_reference = preuve.hash_sha256
    motif_integrite = None
    if not isinstance(hash_reference, str) or re.fullmatch(r"[0-9a-f]{64}", hash_reference) is None:
        motif_integrite = "Hash SHA-256 de référence absent ou invalide"
    else:
        try:
            contenu_verifie = consulter_preuve(db, preuve, commit_on_integrity=False)
            if hashlib.sha256(contenu_verifie).hexdigest() != hash_reference:
                motif_integrite = "Le fichier ne correspond pas au hash SHA-256 du dépôt"
        except (FichierPreuveError, OSError, TypeError, ValueError):
            motif_integrite = "Fichier absent, illisible ou intégrité SHA-256 invalide"

    if motif_integrite is not None:
        preuve.statut = "SUSPECTE"
        _marquer_echec_integrite_transfert(
            db, preuve, demande, agent, motif_integrite
        )
        raise HTTPException(status_code=409, detail="ALERTE_INTEGRITE_TRANSFERT")

    _commit_avec_audits(
        db,
        agent,
        (
            ("INTEGRITE_TRANSFERT_OK", preuve.id),
            ("TRANSFERT_EXECUTE", demande.id),
        ),
    )
    db.expire_all()
    return _demande(db, demande.id)


def executer_export(db: Session, agent: Agent, demande_id: str) -> tuple[bytes, str]:
    agent = _agent_en_base_autorise(db, agent.id, ROLES_OPERATION)
    demande = _demande_a_executer(db, agent, demande_id, "EXPORT")
    preuve = db.execute(
        select(Preuve)
        .where(Preuve.id == demande.preuve_id)
        .with_for_update()
    ).scalar_one_or_none()
    if preuve is None:
        _marquer_echec(db, demande, agent, "ECHEC_EXPORT", "Preuve introuvable à l'exécution")
        raise HTTPException(status_code=409, detail="Preuve introuvable à l'exécution")
    if preuve.detenteur_actuel != demande.demandeur_id or preuve.statut != "INTEGRE":
        _marquer_echec(
            db, demande, agent, "ECHEC_EXPORT", "Détenteur ou statut de preuve modifié"
        )
        raise HTTPException(status_code=409, detail="La preuve a changé depuis la demande")

    try:
        contenu = consulter_preuve(db, preuve, commit_on_integrity=False)
    except FichierPreuveError as exc:
        preuve.statut = "SUSPECTE"
        db.flush()
        _marquer_echec(
            db,
            demande,
            agent,
            "ECHEC_INTEGRITE_EXPORT",
            "La vérification SHA-256 ou le déchiffrement a échoué",
        )
        raise HTTPException(status_code=409, detail="ALERTE_INTEGRITE_EXPORT") from exc

    digest = hashlib.sha256(contenu).hexdigest()
    nom = Path(preuve.nom_fichier.replace("\\", "/")).name
    nom = re.sub(r"[\x00-\x1f\x7f]", "_", nom).strip(" .") or "preuve.bin"
    rapport = {
        "preuve_id": preuve.id,
        "nom_fichier": nom,
        "sha256_attendu": preuve.hash_sha256,
        "sha256_verifie": digest,
        "integrite": digest == preuve.hash_sha256,
        "verifie_le": _maintenant().isoformat(),
    }
    if not rapport["integrite"]:
        # Garde défensive: consulter_preuve effectue déjà cette comparaison.
        preuve.statut = "SUSPECTE"
        db.flush()
        _marquer_echec(
            db, demande, agent, "ECHEC_INTEGRITE_EXPORT", "Hash SHA-256 différent"
        )
        raise HTTPException(status_code=409, detail="ALERTE_INTEGRITE_EXPORT")

    archive = io.BytesIO()
    with zipfile.ZipFile(
        archive, mode="w", compression=zipfile.ZIP_DEFLATED
    ) as zip_fichier:
        zip_fichier.writestr(f"preuve/{nom}", contenu)
        zip_fichier.writestr(
            "rapport_integrite.json",
            json.dumps(rapport, ensure_ascii=False, indent=2).encode("utf-8"),
        )
    payload = archive.getvalue()

    resultat = db.execute(
        update(DemandeValidation)
        .where(
            DemandeValidation.id == demande.id,
            DemandeValidation.statut == "APPROUVEE",
            DemandeValidation.expire_a > _maintenant(),
        )
        .values(statut="EXECUTEE", date_execution=_maintenant())
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="La demande a déjà été exécutée")
    _commit_avec_audit(db, agent, "EXPORT_EXECUTE", demande.id)
    return payload, f"export-preuve-{preuve.id}.zip"


def vue_demande(db: Session, demande: DemandeValidation) -> dict:
    preuve = db.get(Preuve, demande.preuve_id)

    def pseudonyme(agent_id: str | None) -> str | None:
        agent = db.get(Agent, agent_id) if agent_id else None
        return agent.pseudonyme if agent else None

    return {
        "id": demande.id,
        "preuve_id": demande.preuve_id,
        "nom_fichier": preuve.nom_fichier if preuve else None,
        "type_demande": demande.type_demande,
        "statut": demande.statut,
        "demandeur_id": demande.demandeur_id,
        "demandeur": pseudonyme(demande.demandeur_id),
        "destinataire_id": demande.destinataire_id,
        "destinataire": pseudonyme(demande.destinataire_id),
        "validateur_id": demande.validateur_id,
        "validateur": pseudonyme(demande.validateur_id),
        "motif": demande.motif,
        "motif_refus": demande.motif_refus,
        "motif_echec": demande.motif_echec,
        "date_demande": demande.date_demande,
        "date_approbation": demande.date_approbation,
        "date_execution": demande.date_execution,
        "expire_a": demande.expire_a,
    }


def demandes_visibles(db: Session, agent: Agent) -> list[DemandeValidation]:
    conditions = [
        DemandeValidation.demandeur_id == agent.id,
        DemandeValidation.destinataire_id == agent.id,
        DemandeValidation.validateur_id == agent.id,
    ]
    if agent.role.nom in ROLES_CONSULTATION_GLOBALE:
        return list(
            db.scalars(
                select(DemandeValidation).order_by(DemandeValidation.date_demande.desc())
            )
        )
    return list(
        db.scalars(
            select(DemandeValidation)
            .join(Preuve, Preuve.id == DemandeValidation.preuve_id)
            .join(DossierAgent, DossierAgent.dossier_id == Preuve.dossier_id)
            .where(or_(*conditions), DossierAgent.agent_id == agent.id)
            .order_by(DemandeValidation.date_demande.desc())
        )
    )


def demande_visible(db: Session, agent: Agent, demande_id: str) -> DemandeValidation:
    demande = _demande(db, demande_id)
    preuve = _preuve(db, demande.preuve_id)
    autorise = (
        agent.role.nom in ROLES_CONSULTATION_GLOBALE
        or (
            agent.id in (demande.demandeur_id, demande.destinataire_id, demande.validateur_id)
            and preuve.dossier_id is not None
            and est_membre_dossier(db, preuve.dossier_id, agent.id)
        )
    )
    if not autorise:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    return demande
