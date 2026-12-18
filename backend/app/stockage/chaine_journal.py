import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Sequence

from .journal import EvenementJournal

GENESIS_HASH = "0" * 64
VERSION_FORMAT_LEGACY = 0
VERSION_FORMAT_CANONIQUE = 1
_FORMAT_HASH = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class EntreeChainee:
    evenement: EvenementJournal
    hash_precedent: str
    hash_entree: str


@dataclass(frozen=True, slots=True)
class ResultatVerification:
    valide: bool
    entrees_verifiees: int
    position_erreur: int | None
    erreur: str | None
    dernier_hash_valide: str


def serialiser_entree(evenement: EvenementJournal, hash_precedent: str) -> bytes:
    """Produit la représentation JSON canonique versionnée d'une entrée."""
    date = evenement.horodatage
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError("L'horodatage doit inclure un fuseau horaire.")
    donnees = {
        "version": VERSION_FORMAT_CANONIQUE,
        "agent_id": str(evenement.agent_id) if evenement.agent_id is not None else None,
        "action": evenement.action,
        "ressource_id": evenement.ressource_id,
        "horodatage": date.astimezone(UTC).isoformat(timespec="microseconds"),
        "hash_precedent": hash_precedent,
    }
    return json.dumps(
        donnees, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def calculer_hash_entree(evenement: EvenementJournal, hash_precedent: str) -> str:
    """Calcule l'empreinte SHA-256 de la sérialisation canonique."""
    return hashlib.sha256(serialiser_entree(evenement, hash_precedent)).hexdigest()


def calculer_hash_entree_legacy(
    evenement: EvenementJournal, hash_precedent: str
) -> str:
    """Reproduit exactement le format historique séparé par ``|``."""
    date = evenement.horodatage
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError("L'horodatage legacy doit inclure un fuseau horaire.")
    canonique = "|".join(
        (
            hash_precedent,
            str(evenement.agent_id) if evenement.agent_id is not None else "",
            evenement.action,
            evenement.ressource_id or "",
            date.astimezone(UTC).isoformat(),
        )
    )
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()


def creer_entree_chainee(
    evenement: EvenementJournal, hash_precedent: str = GENESIS_HASH
) -> EntreeChainee:
    """Construit une entrée chaînée à partir de l'événement fourni."""
    if not isinstance(hash_precedent, str) or not _FORMAT_HASH.fullmatch(hash_precedent):
        raise ValueError("hash_precedent doit être un hash SHA-256 hexadécimal minuscule.")
    return EntreeChainee(
        evenement, hash_precedent, calculer_hash_entree(evenement, hash_precedent)
    )


def verifier_chaine(entrees: Sequence[EntreeChainee]) -> ResultatVerification:
    """Vérifie chaque entrée dans l'ordre reçu, sans trier la séquence."""
    hash_attendu = GENESIS_HASH
    dernier_valide = GENESIS_HASH

    for position, entree in enumerate(entrees, start=1):
        if not isinstance(entree, EntreeChainee):
            return ResultatVerification(False, position - 1, position,
                                         "L'entrée n'est pas une EntreeChainee.", dernier_valide)
        if not isinstance(entree.hash_precedent, str) or not _FORMAT_HASH.fullmatch(entree.hash_precedent):
            return ResultatVerification(False, position - 1, position,
                                         "Le hash précédent n'est pas un SHA-256 hexadécimal valide.",
                                         dernier_valide)
        if entree.hash_precedent != hash_attendu:
            return ResultatVerification(False, position - 1, position,
                                         "Le hash précédent ne correspond pas à l'entrée précédente.",
                                         dernier_valide)
        if not isinstance(entree.hash_entree, str) or not _FORMAT_HASH.fullmatch(entree.hash_entree):
            return ResultatVerification(False, position - 1, position,
                                         "Le hash enregistré n'est pas un SHA-256 hexadécimal valide.",
                                         dernier_valide)
        try:
            recalcul = calculer_hash_entree(entree.evenement, entree.hash_precedent)
        except (AttributeError, TypeError, ValueError, OverflowError):
            return ResultatVerification(False, position - 1, position,
                                         "Les données de l'événement ne peuvent pas être sérialisées.",
                                         dernier_valide)
        if recalcul != entree.hash_entree:
            return ResultatVerification(False, position - 1, position,
                                         "Le hash recalculé ne correspond pas au hash enregistré.",
                                         dernier_valide)
        hash_attendu = entree.hash_entree
        dernier_valide = entree.hash_entree

    return ResultatVerification(True, len(entrees), None, None, dernier_valide)
