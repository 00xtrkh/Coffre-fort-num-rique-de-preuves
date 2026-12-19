"""Routes F1 (enrôlement) et F7 (suspension, réactivation, révocation) — Nissrin.

Parcours : l'administrateur, authentifié en F2, envoie les captures (visage,
empreinte) et la clé publique Ed25519 générée dans le navigateur de l'agent.
Le serveur contrôle la qualité, extrait les gabarits, les chiffre, crée l'agent
au statut ACTIF et journalise ENROLEMENT dans la même transaction.
Les images brutes restent en mémoire : elles ne sont jamais écrites sur disque
ni en base.
"""

import base64
import re
import uuid
from datetime import date
from typing import Annotated

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..biometrie import empreinte, visage
from ..biometrie.erreurs import QualiteInsuffisante
from ..biometrie.images import charger_image
from ..securite.chiffrement import chiffrer_gabarit
from ..securite.jetons import PORTEE_COMPLETE
from ..securite.rbac import exiger_role
from ..stockage.database import (
    AccesAlternatif,
    Agent,
    DefiNonce,
    GabaritBiometrique,
    Preuve,
    Role,
    get_db,
)
from ..stockage.journal_service import journaliser
from ..stockage.operations_preuves import agent_autorise

router = APIRouter(prefix="/agents", tags=["agents"])

ROLE_ADMIN = "ADMINISTRATEUR"
ROLES_ATTRIBUABLES = ("DEPOSANT", "ENQUETEUR", "ADMINISTRATEUR", "AUDITEUR")
CAPTURES_MIN = 1
CAPTURES_MAX = 3
TAILLE_MAX_IMAGE = 5 * 1024 * 1024  # 5 Mo par image
FORMAT_PSEUDONYME = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")

_admin = exiger_role(ROLE_ADMIN, portees=(PORTEE_COMPLETE,))


class AgentResume(BaseModel):
    id: str
    pseudonyme: str
    role: str
    statut: str
    date_fin_habilitation: date | None = None


def _resume(agent: Agent) -> AgentResume:
    return AgentResume(
        id=agent.id,
        pseudonyme=agent.pseudonyme,
        role=agent.role.nom,
        statut=agent.statut,
        date_fin_habilitation=agent.date_fin_habilitation,
    )


def _decoder_cle_publique(valeur: str) -> bytes:
    """Clé publique Ed25519 brute (32 octets), encodée en base64 URL-safe."""
    try:
        donnees = valeur.strip().encode()
        donnees += b"=" * (-len(donnees) % 4)
        cle = base64.urlsafe_b64decode(donnees)
        Ed25519PublicKey.from_public_bytes(cle)  # lève une erreur si invalide
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clé publique Ed25519 invalide",
        ) from exc
    return cle


async def _lire_captures(fichiers: list[UploadFile], nom: str) -> list:
    """Lit les fichiers en mémoire et les convertit en images (jamais sur disque)."""
    if not CAPTURES_MIN <= len(fichiers) <= CAPTURES_MAX:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Il faut entre {CAPTURES_MIN} et {CAPTURES_MAX} captures {nom}",
        )
    images = []
    for numero, fichier in enumerate(fichiers, start=1):
        contenu = await fichier.read(TAILLE_MAX_IMAGE + 1)
        if len(contenu) > TAILLE_MAX_IMAGE:
            raise HTTPException(
                status_code=413,
                detail=f"Capture {nom} n°{numero} trop volumineuse (5 Mo maximum)",
            )
        try:
            images.append(charger_image(contenu))
        except QualiteInsuffisante as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Capture {nom} n°{numero} : {exc}",
            ) from exc
        del contenu
    return images


def _creer_gabarit(module, images: list, nom: str) -> bytes:
    """Contrôle qualité + extraction ; renvoie le gabarit sérialisé, prêt à chiffrer."""
    try:
        gabarit = module.creer_gabarit(images)
    except QualiteInsuffisante as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Qualité insuffisante ({nom}) : {exc}",
        ) from exc
    return module.vers_octets(gabarit)


@router.post("", response_model=AgentResume, status_code=status.HTTP_201_CREATED)
async def enroler_agent(
    pseudonyme: Annotated[str, Form()],
    role: Annotated[str, Form()],
    cle_publique: Annotated[str, Form()],
    visages: Annotated[list[UploadFile], File()],
    empreintes: Annotated[list[UploadFile], File()],
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_admin)],
    date_fin_habilitation: Annotated[date | None, Form()] = None,
) -> AgentResume:
    administrateur = agent_autorise(db, claims, (ROLE_ADMIN,))

    pseudonyme = pseudonyme.strip().lower()
    if not FORMAT_PSEUDONYME.fullmatch(pseudonyme):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pseudonyme invalide : 3 à 40 caractères parmi a-z, 0-9, « . », « _ », « - »",
        )
    if role not in ROLES_ATTRIBUABLES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rôle inconnu")
    if date_fin_habilitation is not None and date_fin_habilitation < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La date de fin d'habilitation est déjà passée",
        )
    cle = _decoder_cle_publique(cle_publique)

    if db.scalar(select(Agent).where(Agent.pseudonyme == pseudonyme)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Pseudonyme déjà utilisé")
    if db.scalar(select(Agent).where(Agent.cle_publique == cle)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Clé publique déjà enregistrée")
    role_db = db.scalar(select(Role).where(Role.nom == role))
    if role_db is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rôle absent de la base")

    # 1. Captures en mémoire, contrôle qualité et extraction des gabarits.
    images_visage = await _lire_captures(visages, "visage")
    images_empreinte = await _lire_captures(empreintes, "empreinte")
    gabarits = {
        "VISAGE": _creer_gabarit(visage, images_visage, "visage"),
        "EMPREINTE": _creer_gabarit(empreinte, images_empreinte, "empreinte"),
    }
    # Les images brutes ne servent plus : on les libère immédiatement.
    del images_visage, images_empreinte

    # 2. Agent + gabarits chiffrés + journal dans une seule transaction.
    agent = Agent(
        id=str(uuid.uuid4()),
        pseudonyme=pseudonyme,
        role_id=role_db.id,
        statut="EN_ENROLEMENT",
        cle_publique=cle,
        date_fin_habilitation=date_fin_habilitation,
    )
    try:
        db.add(agent)
        db.flush()
        for modalite, gabarit in gabarits.items():
            chiffre, iv = chiffrer_gabarit(
                gabarit, agent.id, modalite
            )  # AES-256-GCM, IV unique
            db.add(
                GabaritBiometrique(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    modalite=modalite,
                    gabarit_chiffre=chiffre,
                    iv=iv,
                )
            )
        # L'agent reste en attente jusqu'à sa première authentification réussie,
        # qui prouve la possession de la clé privée liée à cette clé publique.
        db.flush()
        journaliser(db, administrateur, "ENROLEMENT", agent.id, commit=False)
        db.commit()
    except IntegrityError:
        # Deux enrôlements simultanés avec le même pseudonyme ou la même clé :
        # la contrainte unique de la base tranche, rien n'est créé.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pseudonyme ou clé publique déjà enregistrés",
        ) from None
    except Exception:
        db.rollback()
        raise
    db.refresh(agent)
    return _resume(agent)


@router.get("", response_model=list[AgentResume])
def lister_agents(
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_admin)],
) -> list[AgentResume]:
    agent_autorise(db, claims, (ROLE_ADMIN,))
    agents = db.scalars(select(Agent).order_by(Agent.pseudonyme)).all()
    return [_resume(agent) for agent in agents]


# ---------------------------------------------------------------------------
# F7 : suspension, réactivation et révocation (Nissrin)
# La journalisation transactionnelle (_commit_avec_audit) vient de F6 (Ayoub).
# ---------------------------------------------------------------------------


class ReponseCycleVie(BaseModel):
    agent_id: str
    statut: str
    evenement: str
    preuves_a_reaffecter: list[str] = []


def _commit_avec_audit(db: Session, acteur: Agent, cible: Agent, action: str) -> None:
    """Valide la transition d'état et son événement d'audit dans une transaction.

    Si le journal échoue, tout est annulé (statut, gabarits supprimés, etc.).
    """
    try:
        journaliser(db, acteur, action, cible.id, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cycle de vie annulé : journalisation indisponible",
        ) from exc


def _cible(db: Session, agent_id: str, acteur: Agent) -> Agent:
    cible = db.get(Agent, agent_id)
    if cible is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    if cible.id == acteur.id:
        raise HTTPException(
            status_code=400,
            detail="Un administrateur ne peut pas modifier son propre statut",
        )
    return cible


def _invalider_defis(db: Session, cible: Agent) -> None:
    """Les défis F2 en cours de l'agent ne pourront plus être utilisés.

    Les sessions (JWT) déjà ouvertes sont refusées par le RBAC
    (securite/rbac.py) dès que l'agent n'est plus ACTIF.
    """
    db.execute(delete(DefiNonce).where(DefiNonce.agent_id == cible.id))


@router.post("/{agent_id}/suspension", response_model=ReponseCycleVie)
def suspendre(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_admin)],
) -> ReponseCycleVie:
    """Suspension temporaire : accès bloqué, gabarits et clé conservés."""
    acteur = agent_autorise(db, claims, (ROLE_ADMIN,))
    cible = _cible(db, agent_id, acteur)
    if cible.statut != "ACTIF":
        raise HTTPException(status_code=409, detail="Seul un agent actif peut être suspendu")

    cible.statut = "SUSPENDU"
    _invalider_defis(db, cible)
    _commit_avec_audit(db, acteur, cible, "SUSPENSION")
    return ReponseCycleVie(agent_id=cible.id, statut=cible.statut, evenement="SUSPENSION")


@router.post("/{agent_id}/reactivation", response_model=ReponseCycleVie)
def reactiver(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_admin)],
) -> ReponseCycleVie:
    """Fin de suspension. Une révocation, elle, est définitive."""
    acteur = agent_autorise(db, claims, (ROLE_ADMIN,))
    cible = _cible(db, agent_id, acteur)
    if cible.statut != "SUSPENDU":
        raise HTTPException(status_code=409, detail="Seul un agent suspendu peut être réactivé")

    cible.statut = "ACTIF"
    cible.echecs_consecutifs = 0
    cible.verrouille_jusqua = None
    _commit_avec_audit(db, acteur, cible, "REACTIVATION")
    return ReponseCycleVie(agent_id=cible.id, statut=cible.statut, evenement="REACTIVATION")


@router.post("/{agent_id}/revocation", response_model=ReponseCycleVie)
def revoquer(
    agent_id: str,
    db: Annotated[Session, Depends(get_db)],
    claims: Annotated[dict, Depends(_admin)],
) -> ReponseCycleVie:
    """Révocation définitive.

    - statut REVOQUE : sessions refusées immédiatement, authentification impossible ;
    - gabarits biométriques supprimés ;
    - clé publique révoquée (plus jamais acceptée, conservée pour l'archive) ;
    - accès alternatif F8 désactivé ;
    - pseudonyme et historique conservés dans le journal ;
    - preuves détenues signalées pour réaffectation (transfert F5).
    """
    acteur = agent_autorise(db, claims, (ROLE_ADMIN,))
    cible = _cible(db, agent_id, acteur)
    if cible.statut not in ("ACTIF", "SUSPENDU", "EN_ENROLEMENT"):
        raise HTTPException(status_code=409, detail="L’agent ne peut plus être révoqué")

    cible.statut = "REVOQUE"
    db.execute(delete(GabaritBiometrique).where(GabaritBiometrique.agent_id == cible.id))
    acces = db.get(AccesAlternatif, cible.id)
    if acces is not None:
        acces.actif = False
    _invalider_defis(db, cible)
    _commit_avec_audit(db, acteur, cible, "REVOCATION")

    preuves = db.scalars(
        select(Preuve.id).where(Preuve.detenteur_actuel == cible.id).order_by(Preuve.date_depot)
    ).all()
    return ReponseCycleVie(
        agent_id=cible.id,
        statut=cible.statut,
        evenement="REVOCATION",
        preuves_a_reaffecter=list(preuves),
    )
