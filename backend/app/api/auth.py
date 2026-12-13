"""Routes F2 : authentification biométrique 1:1, anti-rejeu et JWT."""

import base64
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..biometrie import charger_image
from ..biometrie import visage as module_visage
from ..biometrie.anti_usurpation import ModeleAntiUsurpationIndisponible, est_active
from ..biometrie.erreurs import QualiteInsuffisante
from ..decision.authentification import evaluer
from ..securite.chiffrement import dechiffrer_gabarit
from ..securite.etat_agent import (
    agent_utilisable,
    enregistrer_echec,
    reinitialiser_echecs,
)
from ..securite.jetons import creer_jeton, duree_jeton_secondes
from ..securite.nonces import consommer_defi, creer_defi
from ..securite.signatures import message_a_signer, verifier_signature
from ..stockage.database import Agent, GabaritBiometrique, get_db
from ..stockage.journal_service import journaliser

router = APIRouter(prefix="/auth", tags=["auth"])

MESSAGE_GENERIQUE = "Authentification refusée"


class DemandeDefi(BaseModel):
    agent_id: str


class ReponseDefi(BaseModel):
    agent_id: str
    nonce: str
    expire_a: datetime


class ReponseAuth(BaseModel):
    jeton: str
    type: str = "Bearer"
    expire_dans: int
    role: str
    pseudonyme: str


def _decoder_base64url(valeur: str) -> bytes:
    donnees = valeur.encode()
    reste = len(donnees) % 4
    if reste:
        donnees += b"=" * (4 - reste)
    return base64.urlsafe_b64decode(donnees)


def _refuser(db: Session, agent: Agent | None, action: str = "AUTH_REFUS") -> None:
    _journaliser_echec(db, agent, action)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
    )


def _journaliser_echec(
    db: Session,
    agent: Agent | None,
    action: str,
    *,
    incrementer: bool = True,
) -> None:
    """Persiste compteur de refus et trace ensemble, sans masquer un défaut d'audit."""
    try:
        if agent is not None and incrementer:
            enregistrer_echec(db, agent, commit=False)
        journaliser(db, agent, action, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc


def _charger_gabarits(db: Session, agent_id: str) -> dict[str, bytes]:
    lignes = db.execute(
        select(GabaritBiometrique).where(GabaritBiometrique.agent_id == agent_id)
    ).scalars()
    return {
        ligne.modalite: dechiffrer_gabarit(ligne.gabarit_chiffre, ligne.iv)
        for ligne in lignes
    }


@router.post("/defi", response_model=ReponseDefi)
def obtenir_defi(
    demande: DemandeDefi, db: Annotated[Session, Depends(get_db)]
) -> ReponseDefi:
    agent = db.get(Agent, demande.agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    nonce, expire_a = creer_defi(db, agent.id)
    return ReponseDefi(
        agent_id=agent.id,
        nonce=base64.urlsafe_b64encode(nonce).decode(),
        expire_a=expire_a,
    )


@router.post("/verifier", response_model=ReponseAuth)
async def verifier(
    agent_id: Annotated[str, Form()],
    nonce: Annotated[str, Form()],
    signature: Annotated[str, Form()],
    visage: Annotated[UploadFile, File()],
    empreinte: Annotated[UploadFile, File()],
    db: Annotated[Session, Depends(get_db)],
) -> ReponseAuth:
    agent = db.get(Agent, agent_id)
    if not agent_utilisable(agent):
        _refuser(db, agent)

    try:
        nonce_bytes = _decoder_base64url(nonce)
        signature_bytes = _decoder_base64url(signature)
    except Exception:
        _refuser(db, agent)

    if not consommer_defi(db, agent.id, nonce_bytes):
        _journaliser_echec(db, agent, "AUTH_REJEU", incrementer=False)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=MESSAGE_GENERIQUE
        )

    captures = {
        "VISAGE": await visage.read(),
        "EMPREINTE": await empreinte.read(),
    }
    message = message_a_signer(
        nonce_bytes, captures["VISAGE"], captures["EMPREINTE"]
    )
    if not verifier_signature(agent.cle_publique, message, signature_bytes):
        _refuser(db, agent)

    gabarits = _charger_gabarits(db, agent.id)
    scores_precalcules = {}
    # P3 : vérifier la capture signée avant d'émettre une session. MiniFASNet
    # détecte les photos/rejeux; ArcFace reste responsable de reconnaître l'agent.
    if est_active():
        try:
            image_visage = charger_image(captures["VISAGE"])
            vivacite, descripteur_visage = module_visage.evaluer_vivant(image_visage)
        except QualiteInsuffisante as exc:
            _journaliser_echec(db, agent, "AUTH_REFUS", incrementer=False)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Capture invalide"
            ) from exc
        except ModeleAntiUsurpationIndisponible as exc:
            _journaliser_echec(db, agent, "AUTH_REFUS", incrementer=False)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Détection du vivant indisponible",
            ) from exc
        if not vivacite.accepte:
            _refuser(db, agent)
        gabarit_visage = gabarits.get("VISAGE")
        if gabarit_visage is not None:
            similarite = module_visage.comparer(
                module_visage.depuis_octets(gabarit_visage), descripteur_visage
            )
            scores_precalcules["VISAGE"] = (similarite + 1.0) / 2.0

    try:
        resultat = evaluer(gabarits, captures, scores_precalcules)
    except QualiteInsuffisante as exc:
        _journaliser_echec(db, agent, "AUTH_REFUS", incrementer=False)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Capture invalide"
        ) from exc

    if not resultat.accepte:
        _refuser(db, agent)

    reinitialiser_echecs(db, agent, commit=False)
    jeton = creer_jeton(agent)
    try:
        journaliser(db, agent, "AUTH_OK", commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Journalisation indisponible"
        ) from exc
    return ReponseAuth(
        jeton=jeton,
        expire_dans=duree_jeton_secondes(),
        role=agent.role.nom,
        pseudonyme=agent.pseudonyme,
    )
