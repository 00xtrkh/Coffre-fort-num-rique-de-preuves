"""Dépôt SQL versionné du journal d'audit et vérification des signatures."""

import base64
import json
import os
import re
from collections.abc import Callable
from datetime import UTC
from uuid import UUID

from cryptography.hazmat.primitives import serialization
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..securite.signatures import (
    cle_signature_journal,
    identifiant_cle_signature_journal,
    verifier_signature_journal,
    signer_journal,
)
from .chaine_journal import (
    GENESIS_HASH,
    VERSION_FORMAT_CANONIQUE,
    VERSION_FORMAT_LEGACY,
    ResultatVerification,
    calculer_hash_entree,
    calculer_hash_entree_legacy,
    creer_entree_chainee,
)
from .ancrage import Ancrage, AncrageFichier
from .database import JournalAudit
from .journal import EvenementJournal

_CLE_VERROU_JOURNAL = 684231507
_CLE_LEGACY_SANS_IDENTIFIANT = "__legacy_sans_identifiant__"
_FORMAT_HASH = re.compile(r"^[0-9a-f]{64}$")
_FORMAT_CLE_PUBLIQUE = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")
_FORMAT_IDENTIFIANT_CLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _decoder_cle_publique(encoded: str, variable: str) -> bytes:
    if not _FORMAT_CLE_PUBLIQUE.fullmatch(encoded):
        raise ValueError(f"{variable} doit être en base64 URL-safe.")
    try:
        key = base64.b64decode(encoded.encode(), altchars=b"-_", validate=True)
    except Exception as exc:
        raise ValueError(f"{variable} n'est pas en base64 valide.") from exc
    if len(key) != 32:
        raise ValueError(f"{variable} doit contenir 32 octets.")
    return key


def charger_cles_publiques_journal() -> dict[str, bytes]:
    """Charge le registre public historique, sans exposer ni stocker de privé."""
    cles: dict[str, bytes] = {}
    registry = os.getenv("JOURNAL_VERIFYING_KEYS")
    if registry:
        try:
            donnees = json.loads(registry)
        except json.JSONDecodeError as exc:
            raise ValueError("JOURNAL_VERIFYING_KEYS doit être un objet JSON.") from exc
        if not isinstance(donnees, dict):
            raise ValueError("JOURNAL_VERIFYING_KEYS doit être un objet JSON.")
        for identifiant, encoded in donnees.items():
            if not isinstance(identifiant, str) or not _FORMAT_IDENTIFIANT_CLE.fullmatch(
                identifiant
            ):
                raise ValueError("Identifiant invalide dans JOURNAL_VERIFYING_KEYS.")
            if not isinstance(encoded, str):
                raise ValueError("Chaque clé de JOURNAL_VERIFYING_KEYS doit être une chaîne.")
            cles[identifiant] = _decoder_cle_publique(encoded, "JOURNAL_VERIFYING_KEYS")

    identifiant_actif = identifiant_cle_signature_journal()
    single_key = os.getenv("JOURNAL_VERIFYING_KEY")
    if single_key:
        key = _decoder_cle_publique(single_key, "JOURNAL_VERIFYING_KEY")
        if identifiant_actif in cles and cles[identifiant_actif] != key:
            raise ValueError(
                "JOURNAL_VERIFYING_KEY contredit l'entrée active de JOURNAL_VERIFYING_KEYS."
            )
        cles[identifiant_actif] = key

    signing_key = cle_signature_journal()
    if signing_key is not None:
        public_key = signing_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        if identifiant_actif in cles and cles[identifiant_actif] != public_key:
            raise ValueError(
                "La clé publique active ne correspond pas à JOURNAL_SIGNING_KEY."
            )
        cles[identifiant_actif] = public_key

    legacy_key = os.getenv("JOURNAL_LEGACY_VERIFYING_KEY")
    if legacy_key:
        key = _decoder_cle_publique(
            legacy_key, "JOURNAL_LEGACY_VERIFYING_KEY"
        )
        # Cette clé de secours n'a pas d'identifiant configurable et ne doit
        # jamais entrer en collision avec un vrai ID de rotation, tel que "legacy".
        cles[_CLE_LEGACY_SANS_IDENTIFIANT] = key
    return cles


def cle_verification_journal() -> bytes:
    """Compatibilité : retourne la clé publique active configurée ou dérivée."""
    cles = charger_cles_publiques_journal()
    active = cles.get(identifiant_cle_signature_journal())
    if active is None:
        raise ValueError("Configurez une clé publique pour vérifier le journal.")
    return active


class DepotJournalSQL:
    """Ajoute des entrées signées dans la transaction de l'appelant."""

    def __init__(self, db: Session, *, commit: bool = True) -> None:
        self.db = db
        self.commit = commit

    def _verrouiller_tete(self) -> None:
        dialecte = self.db.get_bind().dialect.name
        if dialecte == "postgresql":
            connexion = self.db.connection()
            isolation = connexion.get_isolation_level().upper().replace("_", " ")
            if isolation != "READ COMMITTED":
                raise RuntimeError(
                    "Le journal exige READ COMMITTED pour son verrou consultatif."
                )
            self.db.execute(
                text("SELECT pg_advisory_xact_lock(:cle)"),
                {"cle": _CLE_VERROU_JOURNAL},
            )
        elif dialecte == "sqlite":
            connexion = self.db.connection()
            pilote = connexion.connection.driver_connection
            if pilote.in_transaction:
                # Une transaction métier peut déjà détenir le verrou d'écriture.
                # Cette écriture sans ligne correspondante force aussi l'upgrade
                # d'une transaction de lecture; SQLite refusera un snapshot périmé.
                connexion.exec_driver_sql("UPDATE journal_audit SET id = id WHERE 1 = 0")
            else:
                # Verrou indépendant des lignes, donc aussi sur une table vide.
                connexion.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            raise RuntimeError(f"Dialecte non pris en charge pour le journal: {dialecte}")

    def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
        self._verrouiller_tete()
        dernier = self.db.execute(
            select(JournalAudit).order_by(JournalAudit.id.desc()).limit(1)
        ).scalar_one_or_none()
        if dernier is not None and dernier.format_version not in (
            VERSION_FORMAT_LEGACY,
            VERSION_FORMAT_CANONIQUE,
        ):
            raise RuntimeError(
                "La tête du journal n'a pas de format identifié; migration requise."
            )
        hash_precedent = dernier.hash_entree if dernier is not None else GENESIS_HASH
        entree = creer_entree_chainee(evenement, hash_precedent)
        signature = signer_journal(entree.hash_entree.encode("ascii"))
        self.db.add(
            JournalAudit(
                agent_id=str(evenement.agent_id) if evenement.agent_id is not None else None,
                action=evenement.action,
                ressource_id=evenement.ressource_id,
                horodatage=evenement.horodatage.astimezone(UTC),
                hash_precedent=entree.hash_precedent,
                hash_entree=entree.hash_entree,
                signature=signature,
                format_version=VERSION_FORMAT_CANONIQUE,
                signature_key_id=identifiant_cle_signature_journal(),
            )
        )
        self.db.flush()
        if self.commit:
            self.db.commit()
        return evenement


def _echec_verification(
    position: int, verifies: int, dernier_hash: str, message: str
) -> ResultatVerification:
    return ResultatVerification(False, verifies, position, message, dernier_hash)


def verifier_journal_sql(
    db: Session,
    verifier_signature: Callable[[bytes, bytes, bytes], bool] = verifier_signature_journal,
    cle_publique: bytes | None = None,
) -> ResultatVerification:
    """Vérifie la chaîne mixte v0/v1 et chaque signature avec sa clé identifiée."""
    lignes = list(
        db.execute(select(JournalAudit).order_by(JournalAudit.id)).scalars()
    )
    attendu = GENESIS_HASH
    dernier_valide = GENESIS_HASH
    verifies = 0
    cles = charger_cles_publiques_journal() if cle_publique is None else {}

    for position, ligne in enumerate(lignes, start=1):
        if ligne.format_version not in (
            VERSION_FORMAT_LEGACY,
            VERSION_FORMAT_CANONIQUE,
        ):
            return _echec_verification(
                position, verifies, dernier_valide,
                "Format d'entrée absent ou inconnu; migration à examiner.",
            )
        if not isinstance(ligne.hash_precedent, str) or not _FORMAT_HASH.fullmatch(
            ligne.hash_precedent
        ):
            return _echec_verification(
                position, verifies, dernier_valide, "Hash précédent mal formé."
            )
        if ligne.hash_precedent != attendu:
            return _echec_verification(
                position, verifies, dernier_valide,
                "Le hash précédent ne correspond pas à l'entrée précédente.",
            )
        if not isinstance(ligne.hash_entree, str) or not _FORMAT_HASH.fullmatch(
            ligne.hash_entree
        ):
            return _echec_verification(
                position, verifies, dernier_valide, "Hash d'entrée mal formé."
            )

        try:
            horodatage = ligne.horodatage
            if horodatage.tzinfo is None:
                horodatage = horodatage.replace(tzinfo=UTC)
            evenement = EvenementJournal(
                agent_id=UUID(ligne.agent_id) if ligne.agent_id else None,
                action=ligne.action,
                ressource_id=ligne.ressource_id,
                horodatage=horodatage,
            )
            if ligne.format_version == VERSION_FORMAT_LEGACY:
                hash_recalcule = calculer_hash_entree_legacy(
                    evenement, ligne.hash_precedent
                )
            else:
                hash_recalcule = calculer_hash_entree(
                    evenement, ligne.hash_precedent
                )
        except (AttributeError, TypeError, ValueError, OverflowError):
            return _echec_verification(
                position, verifies, dernier_valide,
                "Les données de l'événement ne peuvent pas être sérialisées.",
            )
        if hash_recalcule != ligne.hash_entree:
            return _echec_verification(
                position, verifies, dernier_valide,
                "Le hash recalculé ne correspond pas au hash enregistré.",
            )

        signature = ligne.signature or b""
        if not signature:
            message = (
                "Signature historique absente; cette entrée n'est pas vérifiable."
                if ligne.format_version == VERSION_FORMAT_LEGACY
                else "La signature Ed25519 est absente."
            )
            return _echec_verification(position, verifies, dernier_valide, message)

        message_signe = ligne.hash_entree.encode("ascii")
        if cle_publique is not None:
            signature_valide = verifier_signature(
                cle_publique, message_signe, signature
            )
        elif ligne.signature_key_id:
            publique = cles.get(ligne.signature_key_id)
            if publique is None:
                return _echec_verification(
                    position, verifies, dernier_valide,
                    f"Clé publique inconnue: {ligne.signature_key_id}.",
                )
            signature_valide = verifier_signature(
                publique, message_signe, signature
            )
        else:
            candidates = list(dict.fromkeys(cles.values()))
            matches = [
                candidate
                for candidate in candidates
                if verifier_signature(candidate, message_signe, signature)
            ]
            signature_valide = len(matches) == 1

        if not signature_valide:
            return _echec_verification(
                position, verifies, dernier_valide,
                "La signature Ed25519 est invalide ou sa clé est ambiguë.",
            )
        verifies += 1
        attendu = ligne.hash_entree
        dernier_valide = ligne.hash_entree

    return ResultatVerification(True, verifies, None, None, dernier_valide)


def ancrer_tete_periodiquement(
    db: Session, ancre: AncrageFichier | None = None
) -> Ancrage:
    """Ancre réellement une tête vérifiée sous le même verrou que les écritures."""
    if db.in_transaction():
        raise RuntimeError("L'ancrage requiert une session sans transaction préalable.")
    DepotJournalSQL(db, commit=False)._verrouiller_tete()
    try:
        verification = verifier_journal_sql(db)
        if not verification.valide:
            raise RuntimeError(
                f"Ancrage refusé car le journal est invalide: {verification.erreur}"
            )
        tete = db.execute(
            select(JournalAudit.id, JournalAudit.hash_entree)
            .order_by(JournalAudit.id.desc())
            .limit(1)
        ).first()
        identifiant, hash_tete = (tete[0], tete[1]) if tete else (None, GENESIS_HASH)
        return (ancre or AncrageFichier()).enregistrer(identifiant, hash_tete)
    finally:
        # Libère le verrou consultatif / BEGIN IMMEDIATE sans écrire en SQL.
        db.rollback()
