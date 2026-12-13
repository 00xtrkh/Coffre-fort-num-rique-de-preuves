"""Télécharge SourceAFIS 3.18.1 et ses dépendances Java dans backend/lib/sourceafis/ (P2).

Usage (depuis backend/) :
    python scripts/installer_sourceafis.py            # dossier par défaut
    python scripts/installer_sourceafis.py --dossier /opt/sourceafis

Les fichiers viennent de Maven Central ; chaque fichier est vérifié avec l'empreinte
SHA-1 publiée à côté de lui. Les fichiers déjà présents et valides ne sont pas
retéléchargés. Le dossier lib/ est ignoré par Git : les .jar ne sont jamais committés.
Il faut aussi Java 17 ou plus récent pour les utiliser (voir docs/sourceafis.md).
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

DEPOT = "https://repo1.maven.org/maven2"
DOSSIER_DEFAUT = Path(__file__).resolve().parents[1] / "lib" / "sourceafis"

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


def _telecharger(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as reponse:
        return reponse.read()


def installer(dossier: Path) -> int:
    dossier.mkdir(parents=True, exist_ok=True)
    for groupe, artefact, version in BIBLIOTHEQUES:
        nom = f"{artefact}-{version}.jar"
        url = f"{DEPOT}/{groupe.replace('.', '/')}/{artefact}/{version}/{nom}"
        attendu = _telecharger(url + ".sha1").decode().split()[0].strip().lower()
        cible = dossier / nom
        if cible.exists() and hashlib.sha1(cible.read_bytes()).hexdigest() == attendu:
            print(f"  déjà présent  {nom}")
            continue
        contenu = _telecharger(url)
        if hashlib.sha1(contenu).hexdigest() != attendu:
            print(f"Empreinte SHA-1 incorrecte pour {nom} : téléchargement refusé", file=sys.stderr)
            return 1
        cible.write_bytes(contenu)
        print(f"  téléchargé    {nom} ({len(contenu) // 1024} Ko)")
    print(f"{len(BIBLIOTHEQUES)} bibliothèques dans {dossier}")
    return 0


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("--dossier", type=Path, default=DOSSIER_DEFAUT)
    sys.exit(installer(analyseur.parse_args().dossier))
