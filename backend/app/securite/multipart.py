"""Bounded in-memory multipart buffering for privacy-sensitive captures.

Starlette's default SpooledTemporaryFile threshold is 1 MiB, which silently
spills larger UploadFile payloads to the container's temporary filesystem.
The app accepts up to six 5-MiB enrolment captures per request; the container
also mounts /tmp as tmpfs as defense in depth.
"""

import os

from starlette.formparsers import MultiPartParser

TAILLE_MAX_CAPTURE = 5 * 1024 * 1024
NOMBRE_MAX_FICHIERS_REQUETE = 6
TAILLE_MAX_CORPS_REQUETE = 32 * 1024 * 1024


def configurer_multipart() -> None:
    valeur = int(os.getenv("MULTIPART_SPOOL_MAX_BYTES", str(TAILLE_MAX_CORPS_REQUETE)))
    if valeur < TAILLE_MAX_CORPS_REQUETE:
        raise ValueError(
            "MULTIPART_SPOOL_MAX_BYTES doit être au moins 32 Mio pour éviter le spool disque"
        )
    # Starlette 1.10 reads this class attribute when constructing each upload.
    MultiPartParser.spool_max_size = valeur
