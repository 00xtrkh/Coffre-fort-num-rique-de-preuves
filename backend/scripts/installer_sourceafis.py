"""Télécharge SourceAFIS 3.18.1 et ses dépendances Java dans backend/lib/sourceafis/ (P2).

Usage (depuis backend/) :
    python scripts/installer_sourceafis.py            # dossier par défaut
    python scripts/installer_sourceafis.py --dossier /opt/sourceafis

Les JAR viennent de Maven Central. Chaque fichier est vérifié avec le SHA-256
publié par le dépôt, ou avec son SHA-1 si Maven Central ne publie pas de SHA-256.
Les téléchargements sont réessayés après une erreur temporaire et les JAR ne
sont installés qu'après vérification. Les JAR déjà présents et valides ne sont
pas retéléchargés. Le dossier lib/ est ignoré par Git.
Il faut aussi Java 17 ou plus récent pour les utiliser (voir docs/sourceafis.md).
"""

import argparse
import hashlib
import http.client
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

DEPOT = "https://repo.maven.apache.org/maven2"
DOSSIER_DEFAUT = Path(__file__).resolve().parents[1] / "lib" / "sourceafis"
TIMEOUT_RESEAU = 60
MAX_TENTATIVES = 5
DELAI_INITIAL_SECONDES = 1
DELAI_MAX_BACKOFF_SECONDES = 16

# groupId, artifactId, version — arbre de dépendances de sourceafis 3.18.1.
BIBLIOTHEQUES = [
    ("com.machinezoo.sourceafis", "sourceafis", "3.18.1"),
    ("com.machinezoo.fingerprintio", "fingerprintio", "1.3.1"),
    ("com.machinezoo.noexception", "noexception", "1.9.1"),
    ("com.machinezoo.closeablescope", "closeablescope", "1.0.1"),
    ("com.machinezoo.stagean", "stagean", "1.3.0"),
    ("it.unimi.dsi", "fastutil", "8.5.12"),
    ("commons-io", "commons-io", "2.15.0"),
    ("com.google.code.gson", "gson", "2.10.1"),
    ("com.fasterxml.jackson.core", "jackson-annotations", "2.15.3"),
    ("com.fasterxml.jackson.core", "jackson-core", "2.15.3"),
    ("com.fasterxml.jackson.core", "jackson-databind", "2.15.3"),
    ("com.fasterxml.jackson.dataformat", "jackson-dataformat-cbor", "2.15.3"),
    ("com.github.mhshams", "jnbis", "2.1.2"),
    ("org.slf4j", "slf4j-api", "2.0.9"),
]


def _delai_backoff(tentative: int) -> float:
    return min(
        DELAI_INITIAL_SECONDES * (2 ** (tentative - 1)),
        DELAI_MAX_BACKOFF_SECONDES,
    )


def _delai_retry(erreur: urllib.error.HTTPError, tentative: int) -> float:
    """Respecte Retry-After, sans raccourcir le backoff local minimal."""
    backoff = _delai_backoff(tentative)
    retry_after = erreur.headers.get("Retry-After") if erreur.headers else None
    if not retry_after:
        return backoff

    try:
        delai_serveur = max(0.0, float(retry_after))
    except ValueError:
        try:
            date_retry = parsedate_to_datetime(retry_after)
            if date_retry.tzinfo is None:
                date_retry = date_retry.replace(tzinfo=UTC)
            delai_serveur = max(
                0.0,
                (date_retry - datetime.now(UTC)).total_seconds(),
            )
        except (TypeError, ValueError, OverflowError):
            return backoff
    return max(backoff, delai_serveur)


def _telecharger(url: str) -> bytes:
    """Télécharge avec un timeout et des retries limités sur les erreurs transitoires."""
    requete = urllib.request.Request(
        url,
        headers={"User-Agent": "Coffre-fort-num-rique-de-preuves/SourceAFIS-installer"},
    )
    for tentative in range(1, MAX_TENTATIVES + 1):
        erreur_reessayer: Exception | None = None
        try:
            with urllib.request.urlopen(requete, timeout=TIMEOUT_RESEAU) as reponse:
                return reponse.read()
        except urllib.error.HTTPError as erreur:
            if erreur.code != 429 and not 500 <= erreur.code <= 599:
                raise
            detail = f"HTTP {erreur.code}"
            erreur_reessayer = erreur
        except (urllib.error.URLError, OSError, http.client.IncompleteRead) as erreur:
            detail = str(getattr(erreur, "reason", erreur))
            erreur_reessayer = erreur

        if tentative == MAX_TENTATIVES:
            print(
                f"  Échec après {MAX_TENTATIVES} tentatives pour {url} ({detail}).",
                file=sys.stderr,
            )
            assert erreur_reessayer is not None
            raise erreur_reessayer

        delai = (
            _delai_retry(erreur_reessayer, tentative)
            if isinstance(erreur_reessayer, urllib.error.HTTPError)
            else _delai_backoff(tentative)
        )
        print(
            f"  {detail} pour {url}; nouvelle tentative "
            f"{tentative + 1}/{MAX_TENTATIVES} dans {delai:g} s.",
            file=sys.stderr,
        )
        time.sleep(delai)

    raise AssertionError("Boucle de téléchargement terminée sans résultat")


def _lire_checksum(url_jar: str) -> tuple[str, str]:
    """Préfère SHA-256, avec repli strict vers le SHA-1 publié par Maven Central."""
    derniere_absence: urllib.error.HTTPError | None = None
    for algorithme in ("sha256", "sha1"):
        try:
            contenu = _telecharger(f"{url_jar}.{algorithme}")
        except urllib.error.HTTPError as erreur:
            if erreur.code == 404:
                derniere_absence = erreur
                continue
            raise

        elements = contenu.decode("ascii").strip().split()
        longueur = hashlib.new(algorithme).digest_size * 2
        if not elements or re.fullmatch(rf"[0-9a-fA-F]{{{longueur}}}", elements[0]) is None:
            raise ValueError(f"Checksum {algorithme} absent ou mal formé pour {url_jar}")
        return algorithme, elements[0].lower()

    raise FileNotFoundError(
        f"Maven Central ne publie ni SHA-256 ni SHA-1 pour {url_jar}"
    ) from derniere_absence


def _checksum_valide(contenu: bytes, algorithme: str, attendu: str) -> bool:
    return hashlib.new(algorithme, contenu).hexdigest() == attendu


def _ecrire_atomiquement(
    cible: Path, contenu: bytes, algorithme: str, attendu: str
) -> None:
    """Vérifie aussi la copie temporaire puis la publie par remplacement atomique."""
    descripteur, chemin_temporaire = tempfile.mkstemp(
        prefix=f".{cible.name}.", suffix=".tmp", dir=cible.parent
    )
    temporaire = Path(chemin_temporaire)
    try:
        with os.fdopen(descripteur, "wb") as fichier:
            fichier.write(contenu)
            fichier.flush()
            os.fsync(fichier.fileno())

        if not _checksum_valide(temporaire.read_bytes(), algorithme, attendu):
            raise OSError(f"Le fichier temporaire de {cible.name} est incomplet ou altéré")
        # mkstemp crée le fichier en 0600 : sans ce chmod, les JAR installés par
        # root restent illisibles pour l'utilisateur applicatif (image Docker).
        os.chmod(temporaire, 0o644)
        os.replace(temporaire, cible)
    finally:
        temporaire.unlink(missing_ok=True)


def installer(dossier: Path) -> int:
    dossier.mkdir(parents=True, exist_ok=True)
    for groupe, artefact, version in BIBLIOTHEQUES:
        nom = f"{artefact}-{version}.jar"
        url = f"{DEPOT}/{groupe.replace('.', '/')}/{artefact}/{version}/{nom}"

        try:
            algorithme, attendu = _lire_checksum(url)
            cible = dossier / nom
            if cible.is_file() and _checksum_valide(cible.read_bytes(), algorithme, attendu):
                os.chmod(cible, 0o644)
                print(f"  déjà présent  {nom} (checksum {algorithme} valide)")
                continue

            contenu = _telecharger(url)
            if not _checksum_valide(contenu, algorithme, attendu):
                print(
                    f"Checksum {algorithme} incorrect pour {nom} : installation refusée.",
                    file=sys.stderr,
                )
                return 1

            _ecrire_atomiquement(cible, contenu, algorithme, attendu)
        except (
            OSError,
            UnicodeError,
            ValueError,
            TimeoutError,
            http.client.IncompleteRead,
            urllib.error.URLError,
        ) as erreur:
            print(f"Échec d'installation de {nom} : {erreur}", file=sys.stderr)
            return 1

        print(f"  téléchargé    {nom} ({len(contenu) // 1024} Ko, {algorithme})")

    print(f"{len(BIBLIOTHEQUES)} bibliothèques dans {dossier}")
    return 0


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--dossier", type=Path, default=DOSSIER_DEFAUT)
    sys.exit(installer(analyseur.parse_args().dossier))
