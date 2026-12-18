"""Migration manuelle, non destructive, des métadonnées de version du journal.

Depuis ``backend`` :
    python -m app.stockage.migration_journal          # aperçu en lecture seule
    python -m app.stockage.migration_journal --apply  # après sauvegarde et arrêt des écritures

Les hashes et signatures existants ne sont jamais modifiés.
"""

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from ..securite.signatures import verifier_signature_journal
from .chaine_journal import (
    VERSION_FORMAT_CANONIQUE,
    VERSION_FORMAT_LEGACY,
    calculer_hash_entree,
    calculer_hash_entree_legacy,
)
from .database import engine
from .journal import EvenementJournal
from .journal_db import (
    _CLE_LEGACY_SANS_IDENTIFIANT,
    charger_cles_publiques_journal,
)


@dataclass(frozen=True, slots=True)
class LigneMigration:
    identifiant: int
    format_version: int | None
    signature_key_id: str | None
    signature_presente: bool
    signature_valide: bool
    lien_precedent_ok: bool
    hash_format_valide: bool
    empreinte_source: str


@dataclass(frozen=True, slots=True)
class RapportMigration:
    colonnes_a_ajouter: tuple[str, ...]
    lignes: tuple[LigneMigration, ...]
    avertissements: tuple[str, ...] = ()

    @property
    def comptes_formats(self) -> dict[int | None, int]:
        comptes: dict[int | None, int] = {}
        for ligne in self.lignes:
            comptes[ligne.format_version] = comptes.get(ligne.format_version, 0) + 1
        return comptes

    @property
    def liens_casses(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant for ligne in self.lignes if not ligne.lien_precedent_ok
        )

    @property
    def formats_inconnus(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant
            for ligne in self.lignes
            if ligne.format_version
            not in (VERSION_FORMAT_LEGACY, VERSION_FORMAT_CANONIQUE)
        )

    @property
    def hashes_incoherents(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant
            for ligne in self.lignes
            if not ligne.hash_format_valide
        )

    @property
    def signatures_sans_cle_identifiee(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant
            for ligne in self.lignes
            if ligne.signature_presente and ligne.signature_key_id is None
        )

    @property
    def signatures_absentes(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant
            for ligne in self.lignes
            if not ligne.signature_presente
        )

    @property
    def signatures_invalides(self) -> tuple[int, ...]:
        return tuple(
            ligne.identifiant
            for ligne in self.lignes
            if ligne.signature_presente and not ligne.signature_valide
        )


def _datetime_utc(valeur: datetime | str) -> datetime:
    if isinstance(valeur, str):
        valeur = datetime.fromisoformat(valeur)
    if valeur.tzinfo is None or valeur.utcoffset() is None:
        valeur = valeur.replace(tzinfo=UTC)
    return valeur.astimezone(UTC)


def _empreinte_contenu(ligne: dict[str, object]) -> str:
    """Empreinte de l'événement, du hash et de la signature, sans métadonnées."""
    valeur_signature = ligne.get("signature")
    signature = (
        bytes(valeur_signature)
        if isinstance(valeur_signature, (bytes, bytearray, memoryview))
        else str(valeur_signature or "").encode("utf-8")
    )
    try:
        date = _datetime_utc(ligne["horodatage"]).isoformat(timespec="microseconds")
    except (AttributeError, TypeError, ValueError, OverflowError):
        date = f"!invalide:{ligne['horodatage']!r}"
    source = {
        "id": ligne["id"],
        "agent_id": ligne["agent_id"],
        "action": ligne["action"],
        "ressource_id": ligne["ressource_id"],
        "horodatage": date,
        "hash_precedent": ligne["hash_precedent"],
        "hash_entree": ligne["hash_entree"],
        "signature_sha256": hashlib.sha256(signature).hexdigest(),
    }
    canonique = json.dumps(
        source, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonique).hexdigest()


def _empreinte_source(ligne: dict[str, object]) -> str:
    """Empreinte de contenu plus métadonnées, pour détecter un aperçu périmé."""
    source = {
        "empreinte_contenu": _empreinte_contenu(ligne),
        "format_version": ligne.get("format_version"),
        "signature_key_id": ligne.get("signature_key_id"),
    }
    canonique = json.dumps(
        source, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonique).hexdigest()


def preparer_migration(connecteur: Engine) -> RapportMigration:
    """Classe les lignes sans écrire dans la base."""
    inspecteur = inspect(connecteur)
    if "journal_audit" not in inspecteur.get_table_names():
        raise RuntimeError("La table journal_audit n'existe pas dans cette base.")
    colonnes = {colonne["name"] for colonne in inspecteur.get_columns("journal_audit")}
    requises = {
        "id",
        "agent_id",
        "action",
        "ressource_id",
        "horodatage",
        "hash_precedent",
        "hash_entree",
        "signature",
    }
    if not requises <= colonnes:
        raise RuntimeError("Le schéma journal_audit ne correspond pas au schéma attendu.")

    champs = [
        "id", "agent_id", "action", "ressource_id", "horodatage",
        "hash_precedent", "hash_entree", "signature",
    ]
    if "format_version" in colonnes:
        champs.append("format_version")
    if "signature_key_id" in colonnes:
        champs.append("signature_key_id")
    with connecteur.connect() as connexion:
        lignes_db = list(
            connexion.execute(
                text(f"SELECT {', '.join(champs)} FROM journal_audit ORDER BY id")
            ).mappings()
        )

    avertissements: tuple[str, ...] = ()
    try:
        cles = charger_cles_publiques_journal()
    except ValueError as exc:
        # L'identification des hashes reste possible sans clé; les signatures
        # resteront non identifiées jusqu'à ce que le registre soit corrigé.
        cles = {}
        avertissements = (str(exc),)
    resultat: list[LigneMigration] = []
    hash_precedent_attendu = "0" * 64
    for ligne in lignes_db:
        lien_ok = ligne["hash_precedent"] == hash_precedent_attendu
        format_version = ligne.get("format_version")
        hash_format_valide = False
        try:
            evenement = EvenementJournal(
                agent_id=UUID(ligne["agent_id"]) if ligne["agent_id"] else None,
                action=ligne["action"],
                ressource_id=ligne["ressource_id"],
                horodatage=_datetime_utc(ligne["horodatage"]),
            )
            hashes_par_format = {
                VERSION_FORMAT_LEGACY: calculer_hash_entree_legacy(
                    evenement, ligne["hash_precedent"]
                ),
                VERSION_FORMAT_CANONIQUE: calculer_hash_entree(
                    evenement, ligne["hash_precedent"]
                ),
            }
            if format_version is None:
                candidats = [
                    version
                    for version, hash_calcule in hashes_par_format.items()
                    if hash_calcule == ligne["hash_entree"]
                ]
                format_version = candidats[0] if len(candidats) == 1 else None
                hash_format_valide = format_version is not None
            elif format_version in hashes_par_format:
                hash_format_valide = (
                    hashes_par_format[format_version] == ligne["hash_entree"]
                )
        except (AttributeError, TypeError, ValueError, OverflowError):
            hash_format_valide = False

        key_id = ligne.get("signature_key_id")
        signature = ligne["signature"] or b""
        signature_valide = False
        if key_id is None and signature and format_version in (
            VERSION_FORMAT_LEGACY,
            VERSION_FORMAT_CANONIQUE,
        ):
            hash_bytes = str(ligne["hash_entree"]).encode("ascii", errors="ignore")
            matches = [
                identifiant
                for identifiant, publique in cles.items()
                if identifiant != _CLE_LEGACY_SANS_IDENTIFIANT
                if verifier_signature_journal(publique, hash_bytes, signature)
            ]
            if len(matches) == 1:
                key_id = matches[0]
                signature_valide = True
        elif key_id is not None and signature and format_version in (
            VERSION_FORMAT_LEGACY,
            VERSION_FORMAT_CANONIQUE,
        ):
            publique = cles.get(key_id)
            if publique is not None:
                hash_bytes = str(ligne["hash_entree"]).encode("ascii", errors="ignore")
                signature_valide = verifier_signature_journal(
                    publique, hash_bytes, signature
                )

        resultat.append(
            LigneMigration(
                identifiant=ligne["id"],
                format_version=format_version,
                signature_key_id=key_id,
                signature_presente=bool(signature),
                signature_valide=signature_valide,
                lien_precedent_ok=lien_ok,
                hash_format_valide=hash_format_valide,
                empreinte_source=_empreinte_source(ligne),
            )
        )
        hash_precedent_attendu = ligne["hash_entree"]

    colonnes_a_ajouter = tuple(
        nom
        for nom in ("format_version", "signature_key_id")
        if nom not in colonnes
    )
    return RapportMigration(colonnes_a_ajouter, tuple(resultat), avertissements)


def appliquer_migration(connecteur: Engine, rapport: RapportMigration) -> None:
    """Ajoute des colonnes nullable et classe les lignes, sans réécrire leur contenu."""
    if rapport.formats_inconnus or rapport.hashes_incoherents or rapport.liens_casses:
        raise RuntimeError(
            "Migration refusée : formats inconnus, hashes incohérents ou liens cassés."
        )
    with connecteur.begin() as connexion:
        if connecteur.dialect.name == "sqlite":
            pilote = connexion.connection.driver_connection
            if not pilote.in_transaction:
                connexion.exec_driver_sql("BEGIN IMMEDIATE")
        elif connecteur.dialect.name == "postgresql":
            connexion.exec_driver_sql(
                "LOCK TABLE journal_audit IN ACCESS EXCLUSIVE MODE"
            )
        else:
            raise RuntimeError(
                f"Dialecte non pris en charge pour la migration : {connecteur.dialect.name}"
            )
        colonnes = {
            colonne["name"]
            for colonne in inspect(connexion).get_columns("journal_audit")
        }
        champs_source = [
            "id", "agent_id", "action", "ressource_id", "horodatage",
            "hash_precedent", "hash_entree", "signature",
        ]
        if "format_version" in colonnes:
            champs_source.append("format_version")
        if "signature_key_id" in colonnes:
            champs_source.append("signature_key_id")
        actuelles = list(
            connexion.execute(
                text(
                    f"SELECT {', '.join(champs_source)} "
                    "FROM journal_audit ORDER BY id"
                )
            ).mappings()
        )
        instantane = [_empreinte_source(dict(ligne)) for ligne in actuelles]
        empreintes_contenu = [
            _empreinte_contenu(dict(ligne)) for ligne in actuelles
        ]
        attendu = [ligne.empreinte_source for ligne in rapport.lignes]
        if instantane != attendu:
            raise RuntimeError(
                "Le journal a changé depuis l'aperçu; relancer la migration à l'arrêt des écritures."
            )
        if "format_version" not in colonnes:
            connexion.exec_driver_sql(
                "ALTER TABLE journal_audit ADD COLUMN format_version SMALLINT"
            )
        if "signature_key_id" not in colonnes:
            connexion.exec_driver_sql(
                "ALTER TABLE journal_audit ADD COLUMN signature_key_id VARCHAR(64)"
            )
        for ligne in rapport.lignes:
            connexion.execute(
                text(
                    "UPDATE journal_audit "
                    "SET format_version = COALESCE(format_version, :version), "
                    "signature_key_id = COALESCE(signature_key_id, :key_id) "
                    "WHERE id = :identifiant"
                ),
                {
                    "version": ligne.format_version,
                    "key_id": ligne.signature_key_id,
                    "identifiant": ligne.identifiant,
                },
            )
        lignes_apres = list(
            connexion.execute(
                text(
                    "SELECT id, agent_id, action, ressource_id, horodatage, "
                    "hash_precedent, hash_entree, signature FROM journal_audit ORDER BY id"
                )
            ).mappings()
        )
        if [_empreinte_contenu(dict(ligne)) for ligne in lignes_apres] != empreintes_contenu:
            raise RuntimeError(
                "La migration a modifié un événement, un hash ou une signature; transaction annulée."
            )
        metadonnees_apres = list(
            connexion.execute(
                text(
                    "SELECT id, format_version, signature_key_id "
                    "FROM journal_audit ORDER BY id"
                )
            ).mappings()
        )
        attendues = [
            (ligne.identifiant, ligne.format_version, ligne.signature_key_id)
            for ligne in rapport.lignes
        ]
        obtenues = [
            (ligne["id"], ligne["format_version"], ligne["signature_key_id"])
            for ligne in metadonnees_apres
        ]
        if obtenues != attendues:
            raise RuntimeError(
                "Les métadonnées migrées ne correspondent pas à l'aperçu; transaction annulée."
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="applique les colonnes et étiquettes après sauvegarde et arrêt des écritures",
    )
    args = parser.parse_args()
    rapport = preparer_migration(engine)
    print(f"Lignes examinées : {len(rapport.lignes)}")
    print(f"Formats identifiés : {rapport.comptes_formats}")
    print(f"Liens de chaîne cassés : {rapport.liens_casses}")
    print(f"Formats non identifiés : {rapport.formats_inconnus}")
    print(f"Hashes incohérents avec leur format : {rapport.hashes_incoherents}")
    print(f"Signatures absentes : {rapport.signatures_absentes}")
    print(f"Signatures invalides ou sans clé de confiance : {rapport.signatures_invalides}")
    print(f"Signatures sans clé identifiée : {rapport.signatures_sans_cle_identifiee}")
    print(f"Colonnes à ajouter : {rapport.colonnes_a_ajouter}")
    print(f"Avertissements de clés : {rapport.avertissements}")
    if args.apply:
        if (
            rapport.formats_inconnus
            or rapport.hashes_incoherents
            or rapport.liens_casses
        ):
            parser.error(
                "application refusée: classer et réparer explicitement les formats ou liens inconnus"
            )
        appliquer_migration(engine, rapport)
        print("Métadonnées appliquées; hashes et signatures inchangés.")
    else:
        print("Aucune écriture effectuée. Relancer avec --apply après sauvegarde.")


if __name__ == "__main__":
    main()
