"""Routes F8 : méthode alternative non biométrique (mode dégradé)."""

import base64
import os
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..securite.chiffrement import ErreurChiffrement, dechiffrer_secret
from ..securite.etat_agent import (
    agent_utilisable,
    en_utc,
    enregistrer_echec,
    reinitialiser_echecs,
)
from ..securite.jetons import (
    PORTEE_COMPLETE,
    PORTEE_CONSULTATION,
    creer_jeton,
)
from ..securite.limitation import limiter, verifier_limite_agent
from ..securite.mot_de_passe import verifier as verifier_mot_de_passe
from ..securite.nonces import consommer_defi
from ..securite.rbac import exiger_role
from ..securite.sessions import cookie_mode, set_session_cookie
from ..securite.signatures import verifier_signature
from ..securite.totp import pas_valide
from ..stockage.database import (
    AccesAlternatif,
    Agent,
    DemandeAccesAlterne,
    get_db,
)
from ..stockage.journal_service import journaliser

router = APIRouter(prefix="/auth/alternatif", tags=["auth-alternatif"])

MESSAGE_GENERIQUE = "Accès alternatif refusé"
# Matrice RBAC de conception : seuls Déposant et Enquêteur valident un accès
# dégradé demandé par un autre agent (jamais Administrateur ni Auditeur).
ROLES_VALIDATION_ALTERNATIVE = ("DEPOSANT", "ENQUETEUR")


class DemandeAcces(BaseModel):
    agent_id: str
    motif: str = Field(min_length=1, max_length=255)


class ReponseDemande(BaseModel):
    demande_id: str
    statut: str
    expire_a: datetime


class DecisionDemande(BaseModel):
    decision: Literal["APPROUVER", "REFUSER"]


class ReponseDecision(BaseModel):
    demande_id: str
    statut: str


class ReponseSession(BaseModel):
    type: str = "Bearer"
    jeton: str | None = None
    expire_dans: int
    expire_a: datetime
    agent_id: str
    portee: str
    role: str
    pseudonyme: str


def _ttl_demande() -> int:
    return int(os.getenv("AUTH_ALTERNE_TTL_DEMANDE", "600"))


def _quota() -> int:
    return int(os.getenv("AUTH_ALTERNE_QUOTA", "1"))


def _duree_jeton() -> int:
    return int(os.getenv("AUTH_ALTERNE_DUREE_JETON", "120"))


def _decoder_base64url(valeur: str) -> bytes:
    donnees = valeur.encode()
    reste = len(donnees) % 4
    if reste:
        donnees += b"=" * (4 - reste)
    return base64.urlsafe_b64decode(donnees)


def _refuser(
    db: Session,
    agent: Agent | None,
    ressource_id: str | None = None,
    *,
    incrementer: bool = False,
) -> None:
    if agent is None:
        # Identifiant inconnu : ne rien écrire dans le journal (anti-gonflement).
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
        )
    try:
        if incrementer:
            enregistrer_echec(db, agent, commit=False)
        journaliser(
            db, agent, "ACCES_ALTERNATIF_REFUS", ressource_id, commit=False
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
    )


def _journaliser_et_valider(
    db: Session, agent: Agent, action: str, ressource_id: str
) -> None:
    """Committe ensemble l'état métier en attente et sa ligne d'audit."""
    try:
        journaliser(db, agent, action, ressource_id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc


def _marquer_expiree(db: Session, demande_id: str, maintenant: datetime) -> bool:
    resultat = db.execute(
        update(DemandeAccesAlterne)
        .where(
            DemandeAccesAlterne.id == demande_id,
            DemandeAccesAlterne.statut == "EN_ATTENTE",
            DemandeAccesAlterne.expire_a <= maintenant,
        )
        .values(statut="EXPIREE", date_decision=maintenant)
        .execution_options(synchronize_session=False)
    )
    return resultat.rowcount == 1


def _consommer_quota(db: Session, demande_id: str, maintenant: datetime) -> bool:
    """Décrémente le quota par mise à jour conditionnelle atomique en base."""
    resultat = db.execute(
        update(DemandeAccesAlterne)
        .where(
            DemandeAccesAlterne.id == demande_id,
            DemandeAccesAlterne.statut == "APPROUVEE",
            DemandeAccesAlterne.expire_a > maintenant,
            DemandeAccesAlterne.utilisations
            < DemandeAccesAlterne.quota_utilisations,
        )
        .values(
            utilisations=DemandeAccesAlterne.utilisations + 1
        )
        .execution_options(synchronize_session=False)
    )
    return resultat.rowcount == 1


def _enregistrer_decision(
    db: Session,
    demande_id: str,
    validateur_id: str,
    statut: str,
    maintenant: datetime,
) -> bool:
    resultat = db.execute(
        update(DemandeAccesAlterne)
        .where(
            DemandeAccesAlterne.id == demande_id,
            DemandeAccesAlterne.statut == "EN_ATTENTE",
            DemandeAccesAlterne.expire_a > maintenant,
        )
        .values(
            validateur_id=validateur_id,
            date_decision=maintenant,
            statut=statut,
        )
        .execution_options(synchronize_session=False)
    )
    return resultat.rowcount == 1


@router.post(
    "/demande",
    response_model=ReponseDemande,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limiter("auth_alt_demande", 20, 60))],
)
def demander(
    payload: DemandeAcces, db: Annotated[Session, Depends(get_db)]
) -> ReponseDemande:
    verifier_limite_agent("auth_alt_demande_agent", payload.agent_id, 5, 60)
    agent = db.get(Agent, payload.agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    acces = db.get(AccesAlternatif, agent.id)
    if acces is None or not acces.actif:
        _refuser(db, agent)

    maintenant = datetime.now(UTC)
    demande = DemandeAccesAlterne(
        id=str(uuid4()),
        demandeur_id=agent.id,
        statut="EN_ATTENTE",
        motif=payload.motif,
        date_demande=maintenant,
        expire_a=maintenant + timedelta(seconds=_ttl_demande()),
        quota_utilisations=_quota(),
    )
    db.add(demande)
    _journaliser_et_valider(db, agent, "ACCES_ALTERNATIF_DEMANDE", demande.id)
    return ReponseDemande(
        demande_id=demande.id, statut=demande.statut, expire_a=demande.expire_a
    )


@router.post(
    "/{demande_id}/valider",
    response_model=ReponseDecision,
    dependencies=[Depends(limiter("auth_alt_valider", 60, 60))],
)
def valider(
    demande_id: str,
    decision: DecisionDemande,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[
        dict,
        Depends(
            exiger_role(*ROLES_VALIDATION_ALTERNATIVE, portees=(PORTEE_COMPLETE,))
        ),
    ],
) -> ReponseDecision:
    """Le second agent est authentifié par biométrie (JWT F2, portée complète)."""

    validateur = db.get(Agent, claims["sub"])
    if validateur is None or validateur.statut != "ACTIF":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Validateur invalide"
        )

    demande = db.get(DemandeAccesAlterne, demande_id)
    if demande is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Demande introuvable"
        )
    if demande.demandeur_id == validateur.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auto-validation interdite",
        )
    if demande.statut != "EN_ATTENTE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Demande déjà traitée",
        )
    maintenant = datetime.now(UTC)
    if en_utc(demande.expire_a) <= maintenant:
        if _marquer_expiree(db, demande.id, maintenant):
            _journaliser_et_valider(
                db, validateur, "ACCES_ALTERNATIF_REFUS", demande.id
            )
        else:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Demande expirée ou déjà traitée",
        )

    nouveau_statut = (
        "APPROUVEE" if decision.decision == "APPROUVER" else "REFUSEE"
    )
    if not _enregistrer_decision(
        db, demande.id, validateur.id, nouveau_statut, maintenant
    ):
        db.rollback()
        # Si l'échéance a été franchie après la lecture initiale, marque et
        # audite l'expiration sans écraser une décision concurrente.
        actualisee = db.execute(
            select(DemandeAccesAlterne)
            .where(DemandeAccesAlterne.id == demande.id)
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        maintenant = datetime.now(UTC)
        if (
            actualisee is not None
            and actualisee.statut == "EN_ATTENTE"
            and en_utc(actualisee.expire_a) <= maintenant
            and _marquer_expiree(db, demande.id, maintenant)
        ):
            _journaliser_et_valider(
                db, validateur, "ACCES_ALTERNATIF_REFUS", demande.id
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Demande expirée"
            )
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Demande déjà traitée ou expirée",
        )

    demande.validateur_id = validateur.id
    demande.date_decision = maintenant
    demande.statut = nouveau_statut
    _journaliser_et_valider(
        db, validateur, "ACCES_ALTERNATIF_VALIDATION", demande.id
    )
    return ReponseDecision(demande_id=demande.id, statut=demande.statut)


@router.post(
    "/verifier",
    response_model=ReponseSession,
    dependencies=[Depends(limiter("auth_alt_verifier", 20, 60))],
)
def verifier_session(
    agent_id: Annotated[str, Form()],
    demande_id: Annotated[str, Form()],
    nonce: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    mot_de_passe: Annotated[str, Form()],
    code_totp: Annotated[str, Form()],
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ReponseSession:
    verifier_limite_agent("auth_alt_verifier_agent", agent_id, 10, 60)
    agent = db.get(Agent, agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    demande = db.get(DemandeAccesAlterne, demande_id)
    if demande is None or demande.demandeur_id != agent.id:
        _refuser(db, agent)
    if demande.statut != "APPROUVEE":
        _refuser(db, agent, demande.id)
    if en_utc(demande.expire_a) <= datetime.now(UTC):
        _refuser(db, agent, demande.id)
    if demande.utilisations >= demande.quota_utilisations:
        _refuser(db, agent, demande.id)

    acces = db.get(AccesAlternatif, agent.id)
    if acces is None or not acces.actif:
        _refuser(db, agent, demande.id)

    try:
        nonce_bytes = _decoder_base64url(nonce)
        signature_bytes = _decoder_base64url(signature)
    except Exception:
        _refuser(db, agent, demande.id)

    message = nonce_bytes
    if not verifier_signature(agent.cle_publique, message, signature_bytes):
        # Sans preuve de possession, ne pas laisser verrouiller le compte cible.
        _refuser(db, agent, demande.id, incrementer=False)
    if not verifier_mot_de_passe(acces.mot_de_passe_hash, mot_de_passe):
        _refuser(db, agent, demande.id, incrementer=True)

    try:
        secret_totp = dechiffrer_secret(
            acces.totp_secret_chiffre, acces.iv, agent.id
        ).decode()
    except ErreurChiffrement:
        _refuser(db, agent, demande.id, incrementer=False)
    pas_totp = pas_valide(secret_totp, code_totp)
    if pas_totp is None:
        _refuser(db, agent, demande.id, incrementer=True)

    # Chaque code TOTP est à usage unique par agent, même présenté avec un
    # nouveau nonce. La mise à jour conditionnelle est atomique et sera
    # commitée avec la consommation du nonce par consommer_defi().
    resultat = db.execute(
        update(AccesAlternatif)
        .where(
            AccesAlternatif.agent_id == agent.id,
            or_(
                AccesAlternatif.dernier_pas_totp.is_(None),
                AccesAlternatif.dernier_pas_totp < pas_totp,
            ),
        )
        .values(dernier_pas_totp=pas_totp)
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        _refuser(db, agent, demande.id, incrementer=True)

    if not consommer_defi(db, agent.id, nonce_bytes):
        journaliser(db, agent, "ACCES_ALTERNATIF_REFUS", demande.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
        )

    # consommer_defi() committe d'abord le nonce par conception, afin de
    # préserver l'anti-rejeu même si l'audit ou le commit du quota échoue.
    if not _consommer_quota(db, demande.id, datetime.now(UTC)):
        _refuser(db, agent, demande.id)
    reinitialiser_echecs(db, agent, commit=False)

    duree = _duree_jeton()
    jeton = creer_jeton(
        agent,
        portee=PORTEE_CONSULTATION,
        duree_secondes=duree,
        claims_supplementaires={
            "demande_id": demande.id,
            "acces_alternatif": True,
        },
    )
    _journaliser_et_valider(db, agent, "ACCES_ALTERNATIF_OK", demande.id)
    if cookie_mode():
        set_session_cookie(response, jeton, duree)
    return ReponseSession(
        jeton=None if cookie_mode() else jeton,
        expire_dans=duree,
        expire_a=datetime.now(UTC) + timedelta(seconds=duree),
        agent_id=agent.id,
        portee=PORTEE_CONSULTATION,
        role=agent.role.nom,
        pseudonyme=agent.pseudonyme,
    )
