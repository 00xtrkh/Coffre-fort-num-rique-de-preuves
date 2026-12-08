"""Service métier du dépôt et de la consultation des preuves."""

from fastapi import UploadFile
from sqlalchemy.orm import Session

from .database import Preuve
from .fichiers import FichierPreuveError, chiffrer_fichier, dechiffrer_et_verifier

MAX_TAILLE_PREUVE = 25 * 1024 * 1024
TYPES_AUTORISES = {
    "application/octet-stream",
    "application/pdf",
    "image/jpeg",
    "image/png",
    "text/plain",
}


async def deposer_preuve(db: Session, fichier: UploadFile, agent_id: str) -> Preuve:
    """Dépose une preuve chiffrée et enregistre uniquement ses métadonnées."""

    # F3 demande de contrôler le type et la taille avant le stockage.
    if fichier.content_type not in TYPES_AUTORISES:
        raise FichierPreuveError("Type de fichier non autorisé")
    contenu = await fichier.read()
    if not contenu:
        raise FichierPreuveError("Le fichier est vide")
    if len(contenu) > MAX_TAILLE_PREUVE:
        raise FichierPreuveError("Fichier trop volumineux")
    import uuid

    preuve_id = str(uuid.uuid4())
    chemin, digest, cle_enveloppee, iv_fichier, iv_cle = chiffrer_fichier(
        contenu, preuve_id
    )
    nom = (fichier.filename or "preuve.bin").replace("\\", "/").split("/")[-1]
    preuve = Preuve(
        id=preuve_id,
        nom_fichier=nom,
        depose_par=agent_id,
        detenteur_actuel=agent_id,
        hash_sha256=digest,
        chemin_fichier_chiffre=chemin,
        cle_enveloppee=cle_enveloppee,
        iv=iv_fichier,
        iv_cle=iv_cle,
    )
    db.add(preuve)
    db.commit()
    db.refresh(preuve)
    return preuve


def consulter_preuve(
    db: Session, preuve: Preuve, *, commit_on_integrity: bool = True
) -> bytes:
    """Vérifie l'intégrité puis retourne le contenu déchiffré."""

    # F4 exige que le hash soit recalculé avant de servir le fichier.
    try:
        contenu = dechiffrer_et_verifier(
            preuve.chemin_fichier_chiffre,
            preuve.cle_enveloppee,
            preuve.iv,
            preuve.iv_cle,
            preuve.hash_sha256,
        )
    except FichierPreuveError:
        preuve.statut = "SUSPECTE"
        if commit_on_integrity:
            db.commit()
        raise
    return contenu
