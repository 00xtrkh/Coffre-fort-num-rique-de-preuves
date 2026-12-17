"""Ancrage Ed25519 append-only sur un stockage persistant hors PostgreSQL.

Le fichier JSONL conserve chaque point de contrôle. Le fichier compagnon ``.head``
sert de témoin local de la tête et permet de détecter une troncature du journal
des ancrages. Ces deux fichiers doivent résider sur le volume dédié monté par
Docker Compose.
"""

import base64
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .chaine_journal import GENESIS_HASH

_VERSION = 1
_ID_CLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_BASE64URL = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")
_PREFIXE_HASH = b"coffre-fort/audit-anchor/v1\0"
_ZERO_HASH = "0" * 64


@dataclass(frozen=True, slots=True)
class Ancrage:
    sequence: int
    identifiant_entree: int | None
    hash_tete: str
    hash_precedent_ancrage: str
    horodatage: str
    signature_key_id: str
    hash_ancrage: str
    signature: str


@dataclass(frozen=True, slots=True)
class EtatAncrages:
    present: bool
    valide: bool
    nombre: int
    position_erreur: int | None
    erreur: str | None
    dernier: Ancrage | None
    ancrages: tuple[Ancrage, ...] = ()


def _decoder_base64(valeur: str, nom: str) -> bytes:
    if not isinstance(valeur, str) or not _BASE64URL.fullmatch(valeur):
        raise ValueError(f"{nom} doit être en base64 URL-safe.")
    try:
        resultat = base64.b64decode(valeur.encode("ascii"), altchars=b"-_", validate=True)
    except Exception as exc:
        raise ValueError(f"{nom} n'est pas en base64 valide.") from exc
    if len(resultat) != 32:
        raise ValueError(f"{nom} doit contenir 32 octets.")
    return resultat


def _encoder_base64(valeur: bytes) -> str:
    return base64.urlsafe_b64encode(valeur).decode("ascii")


def _decoder_signature(valeur: str) -> bytes:
    if not isinstance(valeur, str) or not _BASE64URL.fullmatch(valeur):
        raise ValueError("signature d'ancrage mal formée")
    try:
        resultat = base64.b64decode(valeur.encode("ascii"), altchars=b"-_", validate=True)
    except Exception as exc:
        raise ValueError("signature d'ancrage mal formée") from exc
    if len(resultat) != 64:
        raise ValueError("signature d'ancrage de longueur invalide")
    return resultat


def _cle_privee() -> Ed25519PrivateKey:
    encoded = os.getenv("JOURNAL_ANCHOR_SIGNING_KEY")
    if not encoded:
        raise ValueError("JOURNAL_ANCHOR_SIGNING_KEY doit être configurée.")
    return Ed25519PrivateKey.from_private_bytes(
        _decoder_base64(encoded, "JOURNAL_ANCHOR_SIGNING_KEY")
    )


def identifiant_cle_ancrage() -> str:
    identifiant = os.getenv("JOURNAL_ANCHOR_SIGNING_KEY_ID", "anchor-default")
    if not _ID_CLE.fullmatch(identifiant):
        raise ValueError("JOURNAL_ANCHOR_SIGNING_KEY_ID est invalide.")
    return identifiant


def charger_cles_publiques_ancrage() -> dict[str, bytes]:
    """Charge les clés historiques de confiance et vérifie la clé active."""
    cles: dict[str, bytes] = {}
    registre = os.getenv("JOURNAL_ANCHOR_VERIFYING_KEYS")
    if registre:
        try:
            valeurs = json.loads(registre)
        except json.JSONDecodeError as exc:
            raise ValueError("JOURNAL_ANCHOR_VERIFYING_KEYS doit être un objet JSON.") from exc
        if not isinstance(valeurs, dict):
            raise ValueError("JOURNAL_ANCHOR_VERIFYING_KEYS doit être un objet JSON.")
        for identifiant, valeur in valeurs.items():
            if not isinstance(identifiant, str) or not _ID_CLE.fullmatch(identifiant):
                raise ValueError("Identifiant invalide dans JOURNAL_ANCHOR_VERIFYING_KEYS.")
            cles[identifiant] = _decoder_base64(
                valeur, "JOURNAL_ANCHOR_VERIFYING_KEYS"
            )

    identifiant = identifiant_cle_ancrage()
    cle_publique_env = os.getenv("JOURNAL_ANCHOR_VERIFYING_KEY")
    if cle_publique_env:
        cles_env = _decoder_base64(cle_publique_env, "JOURNAL_ANCHOR_VERIFYING_KEY")
        if identifiant in cles and cles[identifiant] != cles_env:
            raise ValueError("La clé active contredit JOURNAL_ANCHOR_VERIFYING_KEYS.")
        cles[identifiant] = cles_env

    cle_privee_env = os.getenv("JOURNAL_ANCHOR_SIGNING_KEY")
    if cle_privee_env:
        privee = Ed25519PrivateKey.from_private_bytes(
            _decoder_base64(cle_privee_env, "JOURNAL_ANCHOR_SIGNING_KEY")
        )
        publique = privee.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        if identifiant in cles and cles[identifiant] != publique:
            raise ValueError("La clé publique active ne correspond pas à la clé privée d'ancrage.")
        cles[identifiant] = publique
    return cles


def valider_cles_publiques_ancrage() -> dict[str, bytes]:
    """Vérifie que la clé publique active d'ancrage est disponible.

    Le backend n'a besoin que des clés publiques pour vérifier les ancrages ;
    la clé privée reste réservée au worker d'ancrage.
    """
    cles = charger_cles_publiques_ancrage()
    identifiant = identifiant_cle_ancrage()
    if identifiant not in cles:
        raise ValueError(
            "Configurez JOURNAL_ANCHOR_VERIFYING_KEY (ou "
            "JOURNAL_ANCHOR_VERIFYING_KEYS) pour la clé active d'ancrage."
        )
    return cles


def valider_configuration_ancrage() -> None:
    """Échoue tôt côté worker si la clé privée ou le registre est invalide."""
    _cle_privee()
    valider_cles_publiques_ancrage()


def _canonique(valeur: dict[str, object]) -> bytes:
    return json.dumps(
        valeur, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _payload(ancrage: Ancrage) -> dict[str, object]:
    return {
        "version": _VERSION,
        "sequence": ancrage.sequence,
        "identifiant_entree": ancrage.identifiant_entree,
        "hash_tete": ancrage.hash_tete,
        "hash_precedent_ancrage": ancrage.hash_precedent_ancrage,
        "horodatage": ancrage.horodatage,
        "signature_key_id": ancrage.signature_key_id,
    }


def _hash_ancrage(payload: dict[str, object]) -> str:
    return hashlib.sha256(_PREFIXE_HASH + _canonique(payload)).hexdigest()


def _ligne(ancrage: Ancrage) -> bytes:
    valeur = _payload(ancrage)
    valeur["hash_ancrage"] = ancrage.hash_ancrage
    valeur["signature"] = ancrage.signature
    return _canonique(valeur) + b"\n"


@contextmanager
def _verrou_fichier(chemin: Path) -> Iterator[None]:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a+b") as fichier:
        if os.name == "nt":
            import msvcrt

            fichier.seek(0, os.SEEK_END)
            if fichier.tell() == 0:
                fichier.write(b"\0")
                fichier.flush()
            fichier.seek(0)
            msvcrt.locking(fichier.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                fichier.seek(0)
                msvcrt.locking(fichier.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fichier.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fichier.fileno(), fcntl.LOCK_UN)


class AncrageFichier:
    """Stockage append-only JSONL, verrouillé et persistant sur un volume dédié."""

    def __init__(self, chemin: str | Path | None = None) -> None:
        self.chemin = Path(
            chemin or os.getenv("JOURNAL_ANCHOR_FILE", "./audit_anchors/journal.jsonl")
        )
        self.chemin_tete = self.chemin.with_name(self.chemin.name + ".head")
        self.chemin_verrou = self.chemin.with_name(self.chemin.name + ".lock")

    def _lire_ledger(self) -> tuple[list[Ancrage], str | None, int | None]:
        if not self.chemin.exists():
            return [], None, None
        contenu = self.chemin.read_bytes()
        if not contenu:
            return [], "Le fichier d'ancrages est vide ou tronqué.", 1
        if not contenu.endswith(b"\n"):
            return [], "Le dernier ancrage est incomplet.", contenu.count(b"\n") + 1
        resultat: list[Ancrage] = []
        precedent_ancrage = _ZERO_HASH
        dernier_id = 0
        cles = charger_cles_publiques_ancrage()
        for position, brut in enumerate(contenu.splitlines(), start=1):
            try:
                objet = json.loads(brut)
                attendus = {
                    "version", "sequence", "identifiant_entree", "hash_tete",
                    "hash_precedent_ancrage", "horodatage", "signature_key_id",
                    "hash_ancrage", "signature",
                }
                if not isinstance(objet, dict) or set(objet) != attendus:
                    raise ValueError("structure inattendue")
                if (
                    type(objet["version"]) is not int
                    or objet["version"] != _VERSION
                    or type(objet["sequence"]) is not int
                    or objet["sequence"] != position
                ):
                    raise ValueError("version ou séquence inattendue")
                identifiant_entree = objet["identifiant_entree"]
                if identifiant_entree is not None and (
                    not isinstance(identifiant_entree, int)
                    or isinstance(identifiant_entree, bool)
                    or identifiant_entree < 1
                ):
                    raise ValueError("identifiant d'entrée invalide")
                id_courant = identifiant_entree or 0
                if identifiant_entree is None and objet["hash_tete"] != GENESIS_HASH:
                    raise ValueError("la tête genesis ne correspond pas au hash genesis")
                if position > 1 and id_courant <= dernier_id:
                    raise ValueError("la tête du journal n'avance pas")
                horodatage = datetime.fromisoformat(objet["horodatage"])
                if horodatage.tzinfo is None or horodatage.utcoffset() is None:
                    raise ValueError("horodatage sans fuseau")
                horodatage_canonique = horodatage.astimezone(UTC).isoformat(
                    timespec="microseconds"
                )
                if horodatage_canonique != objet["horodatage"]:
                    raise ValueError("horodatage non canonique")
                if objet["hash_precedent_ancrage"] != precedent_ancrage:
                    raise ValueError("chaîne d'ancrages rompue")
                if not isinstance(objet["hash_tete"], str) or not re.fullmatch(
                    r"[0-9a-f]{64}", objet["hash_tete"]
                ):
                    raise ValueError("hash de tête invalide")
                payload = {cle: objet[cle] for cle in (
                    "version", "sequence", "identifiant_entree", "hash_tete",
                    "hash_precedent_ancrage", "horodatage", "signature_key_id",
                )}
                hash_calcule = _hash_ancrage(payload)
                if objet["hash_ancrage"] != hash_calcule:
                    raise ValueError("hash d'ancrage modifié")
                cle_id = objet["signature_key_id"]
                if not isinstance(cle_id, str) or not _ID_CLE.fullmatch(cle_id):
                    raise ValueError("identifiant de clé invalide")
                publique = cles.get(cle_id)
                if publique is None:
                    raise ValueError(f"clé de vérification inconnue: {cle_id}")
                signature = _decoder_signature(objet["signature"])
                try:
                    Ed25519PublicKey.from_public_bytes(publique).verify(
                        signature, hash_calcule.encode("ascii")
                    )
                except (InvalidSignature, ValueError) as exc:
                    raise ValueError("signature d'ancrage invalide") from exc
                ancrage = Ancrage(
                    sequence=position,
                    identifiant_entree=identifiant_entree,
                    hash_tete=objet["hash_tete"],
                    hash_precedent_ancrage=objet["hash_precedent_ancrage"],
                    horodatage=objet["horodatage"],
                    signature_key_id=cle_id,
                    hash_ancrage=hash_calcule,
                    signature=objet["signature"],
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                return resultat, f"Ancrage invalide: {exc}.", position
            resultat.append(ancrage)
            precedent_ancrage = ancrage.hash_ancrage
            dernier_id = id_courant
        return resultat, None, None

    def verifier(self) -> EtatAncrages:
        """Vérifie la chaîne signée et le témoin local de la dernière entrée."""
        with _verrou_fichier(self.chemin_verrou):
            existe_ledger = self.chemin.exists()
            existe_tete = self.chemin_tete.exists()
            if not existe_ledger and not existe_tete:
                return EtatAncrages(False, False, 0, None, "Aucun ancrage disponible.", None)
            if existe_ledger != existe_tete:
                return EtatAncrages(
                    True, False, 0, 1,
                    "Le journal des ancrages ou son témoin local a disparu.", None,
                )
            ancrages, erreur, position = self._lire_ledger()
            if erreur:
                return EtatAncrages(True, False, len(ancrages), position, erreur,
                                    ancrages[-1] if ancrages else None, tuple(ancrages))
            try:
                tete = json.loads(self.chemin_tete.read_text(encoding="utf-8"))
                if set(tete) != {"sequence", "hash_ancrage"}:
                    raise ValueError("structure du témoin invalide")
            except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
                return EtatAncrages(True, False, len(ancrages), len(ancrages) or 1,
                                    f"Témoin d'ancrage illisible: {exc}.",
                                    ancrages[-1] if ancrages else None, tuple(ancrages))
            if not ancrages:
                return EtatAncrages(True, False, 0, 1, "Le témoin existe sans ancrage.", None)
            dernier = ancrages[-1]
            if tete != {"sequence": dernier.sequence, "hash_ancrage": dernier.hash_ancrage}:
                return EtatAncrages(
                    True, False, len(ancrages), len(ancrages),
                    "Le témoin local ne correspond pas au dernier ancrage.",
                    dernier, tuple(ancrages),
                )
            return EtatAncrages(True, True, len(ancrages), None, None, dernier,
                                tuple(ancrages))

    def enregistrer(self, identifiant_entree: int | None, hash_tete: str) -> Ancrage:
        """Ajoute un ancrage signé; récupère un append validé interrompu par crash."""
        if not isinstance(hash_tete, str) or not re.fullmatch(r"[0-9a-f]{64}", hash_tete):
            raise ValueError("hash_tete doit être un SHA-256 hexadécimal minuscule.")
        if (identifiant_entree is None and hash_tete != GENESIS_HASH) or (
            identifiant_entree is not None
            and (
                not isinstance(identifiant_entree, int)
                or isinstance(identifiant_entree, bool)
                or identifiant_entree < 1
            )
        ):
            raise ValueError("La tête du journal est incohérente.")

        with _verrou_fichier(self.chemin_verrou):
            ancrages, erreur, position = self._lire_ledger()
            if erreur:
                raise RuntimeError(f"Ancrage non modifié: {erreur} (position {position}).")
            if not self.chemin.exists() and self.chemin_tete.exists():
                raise RuntimeError("Le témoin subsiste mais le journal des ancrages a disparu.")

            dernier = ancrages[-1] if ancrages else None
            if dernier:
                temoin = None
                if self.chemin_tete.exists():
                    try:
                        temoin = json.loads(self.chemin_tete.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError) as exc:
                        raise RuntimeError("Témoin d'ancrage illisible.") from exc
                if temoin != {"sequence": dernier.sequence, "hash_ancrage": dernier.hash_ancrage}:
                    precedent = ancrages[-2] if len(ancrages) > 1 else None
                    temoin_precedent = (
                        {"sequence": precedent.sequence, "hash_ancrage": precedent.hash_ancrage}
                        if precedent else None
                    )
                    # Append durable mais pointeur non actualisé : récupération idempotente.
                    if temoin != temoin_precedent:
                        raise RuntimeError("Le témoin ne correspond pas à une interruption récupérable.")
                    self._ecrire_tete(dernier)
                if dernier.identifiant_entree == identifiant_entree and dernier.hash_tete == hash_tete:
                    return dernier
                ancien_id = dernier.identifiant_entree or 0
                nouvel_id = identifiant_entree or 0
                if nouvel_id <= ancien_id:
                    raise RuntimeError("La tête PostgreSQL est antérieure au dernier ancrage.")
                hash_precedent = dernier.hash_ancrage
                sequence = dernier.sequence + 1
            else:
                if self.chemin_tete.exists():
                    raise RuntimeError("Le témoin subsiste sans journal d'ancrages.")
                hash_precedent = _ZERO_HASH
                sequence = 1

            maintenant = datetime.now(UTC).isoformat(timespec="microseconds")
            key_id = identifiant_cle_ancrage()
            vide = Ancrage(
                sequence, identifiant_entree, hash_tete, hash_precedent,
                maintenant, key_id, "", "",
            )
            digest = _hash_ancrage(_payload(vide))
            signature = _encoder_base64(_cle_privee().sign(digest.encode("ascii")))
            resultat = Ancrage(
                sequence, identifiant_entree, hash_tete, hash_precedent,
                maintenant, key_id, digest, signature,
            )
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.chemin, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                ligne = memoryview(_ligne(resultat))
                while ligne:
                    ecrits = os.write(fd, ligne)
                    if ecrits <= 0:
                        raise OSError("Écriture incomplète du journal d'ancrages.")
                    ligne = ligne[ecrits:]
                os.fsync(fd)
            finally:
                os.close(fd)
            self._ecrire_tete(resultat)
            return resultat

    def _ecrire_tete(self, ancrage: Ancrage) -> None:
        donnees = _canonique({
            "sequence": ancrage.sequence,
            "hash_ancrage": ancrage.hash_ancrage,
        })
        self.chemin_tete.parent.mkdir(parents=True, exist_ok=True)
        fd, temporaire = tempfile.mkstemp(
            prefix=self.chemin_tete.name + ".", dir=self.chemin_tete.parent
        )
        try:
            with os.fdopen(fd, "wb") as fichier:
                fichier.write(donnees)
                fichier.flush()
                os.fsync(fichier.fileno())
            os.replace(temporaire, self.chemin_tete)
            if os.name != "nt":
                repertoire = os.open(self.chemin_tete.parent, os.O_RDONLY)
                try:
                    os.fsync(repertoire)
                finally:
                    os.close(repertoire)
        finally:
            if os.path.exists(temporaire):
                os.unlink(temporaire)
