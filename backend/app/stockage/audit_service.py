"""Vérification coordonnée de la chaîne PostgreSQL et de ses ancrages."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .ancrage import AncrageFichier, EtatAncrages
from .chaine_journal import GENESIS_HASH
from .database import JournalAudit
from .journal_db import verifier_journal_sql


@dataclass(frozen=True, slots=True)
class ResumeAncrage:
    etat: str
    present: bool
    nombre: int
    sequence: int | None
    identifiant_entree: int | None
    hash_tete: str | None
    horodatage: datetime | None
    position_erreur: int | None
    erreur: str | None


@dataclass(frozen=True, slots=True)
class ResultatAudit:
    valide: bool
    entrees_verifiees: int
    position_erreur: int | None
    type_anomalie: str | None
    erreur: str | None
    dernier_hash_valide: str
    ancrage: ResumeAncrage


def _resume(etat: str, ancrages: EtatAncrages) -> ResumeAncrage:
    dernier = ancrages.dernier
    return ResumeAncrage(
        etat=etat,
        present=ancrages.present,
        nombre=ancrages.nombre,
        sequence=dernier.sequence if dernier else None,
        identifiant_entree=dernier.identifiant_entree if dernier else None,
        hash_tete=dernier.hash_tete if dernier else None,
        horodatage=(
            datetime.fromisoformat(dernier.horodatage) if dernier else None
        ),
        position_erreur=ancrages.position_erreur,
        erreur=ancrages.erreur,
    )


def _type_anomalie(message: str | None) -> str:
    texte = (message or "").lower()
    if "signature" in texte:
        return "SIGNATURE_INVALIDE"
    if "format" in texte or "version" in texte:
        return "FORMAT_INCONNU"
    if "hash" in texte or "chaîne" in texte or "precedent" in texte:
        return "CHAINE_INCOHERENTE"
    return "DONNEES_JOURNAL_INVALIDES"


def verifier_audit_complet(
    db: Session, ancrages: AncrageFichier
) -> ResultatAudit:
    """Vérifie toute la chaîne puis chaque point d'ancrage signé.

    Un ancrage plus ancien que la tête PostgreSQL est signalé comme retardé,
    sans invalider la chaîne déjà ancrée : les nouvelles lignes sont vérifiées
    par leurs hashes et signatures, mais ne sont pas encore protégées contre
    une suppression de queue jusqu'au prochain passage du worker.
    """
    chaine = verifier_journal_sql(db)
    lignes = list(
        db.execute(
            select(JournalAudit.id, JournalAudit.hash_entree).order_by(JournalAudit.id)
        )
    )
    hashes_par_id = {identifiant: hash_entree for identifiant, hash_entree in lignes}
    positions_par_id = {
        identifiant: position
        for position, (identifiant, _hash) in enumerate(lignes, start=1)
    }
    tete_id = lignes[-1][0] if lignes else None
    tete_hash = lignes[-1][1] if lignes else GENESIS_HASH

    etat = ancrages.verifier()
    dernier_resume = _resume(
        "ABSENT" if not etat.present else ("NON_COMPARE" if etat.valide else "INVALIDE"),
        etat,
    )
    if not chaine.valide:
        return ResultatAudit(
            False, chaine.entrees_verifiees, chaine.position_erreur,
            _type_anomalie(chaine.erreur), chaine.erreur,
            chaine.dernier_hash_valide, dernier_resume,
        )
    if not etat.valide or etat.dernier is None:
        code = "ANCRAGE_ABSENT" if not etat.present else "ANCRAGE_INVALIDE"
        return ResultatAudit(
            False, chaine.entrees_verifiees, etat.position_erreur, code,
            etat.erreur or "Aucun ancrage vérifiable.",
            chaine.dernier_hash_valide, dernier_resume,
        )

    for ancrage in etat.ancrages:
        if ancrage.identifiant_entree is None:
            correspond = ancrage.hash_tete == GENESIS_HASH
        else:
            correspond = (
                hashes_par_id.get(ancrage.identifiant_entree) == ancrage.hash_tete
            )
        if not correspond:
            resume = _resume("JOURNAL_DIVERGENT", etat)
            identifiant_ancre = ancrage.identifiant_entree
            position = (
                positions_par_id.get(identifiant_ancre)
                if identifiant_ancre is not None
                else 1
            )
            if position is None:
                position = sum(
                    1 for identifiant in hashes_par_id if identifiant < identifiant_ancre
                ) + 1
            return ResultatAudit(
                False, chaine.entrees_verifiees, position,
                "ANCRAGE_JOURNAL_DIVERGENT",
                "Un ancrage ne correspond plus à l'historique PostgreSQL; des entrées ont pu disparaître ou changer.",
                chaine.dernier_hash_valide, resume,
            )

    dernier = etat.dernier
    if dernier.identifiant_entree is None:
        ancrage_en_retard = tete_id is not None
    else:
        ancrage_en_retard = (tete_id or 0) > dernier.identifiant_entree
    etat_nom = "EN_RETARD" if ancrage_en_retard else "A_JOUR"
    resume = _resume(etat_nom, etat)
    # Une vérification de signature peut être réussie alors que le dernier
    # lot attend son prochain ancrage; cet état est exposé séparément à l'API.
    return ResultatAudit(
        True, chaine.entrees_verifiees, None, None, None,
        chaine.dernier_hash_valide, resume,
    )
