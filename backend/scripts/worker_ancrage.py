"""Worker périodique d'ancrage du journal, relançable après interruption."""

import logging
import os
import time

from app.securite.configuration import valider_cles_journal_et_ancrage
from app.stockage.ancrage import valider_configuration_ancrage
from app.stockage.database import SessionLocal
from app.stockage.journal_db import ancrer_tete_periodiquement

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("audit-anchor-worker")


def intervalle_secondes() -> int:
    try:
        valeur = int(os.getenv("JOURNAL_ANCHOR_INTERVAL_SECONDS", "60"))
    except ValueError as exc:
        raise RuntimeError("JOURNAL_ANCHOR_INTERVAL_SECONDS doit être un entier.") from exc
    if not 5 <= valeur <= 86400:
        raise RuntimeError("JOURNAL_ANCHOR_INTERVAL_SECONDS doit être entre 5 et 86400.")
    return valeur


def main() -> int:
    valider_configuration_ancrage()
    valider_cles_journal_et_ancrage()
    intervalle = intervalle_secondes()
    logger.info("Worker démarré; intervalle=%s s", intervalle)
    while True:
        try:
            with SessionLocal() as db:
                ancrage = ancrer_tete_periodiquement(db)
            logger.info(
                "Tête ancrée: sequence=%s entrée=%s hash=%s",
                ancrage.sequence,
                ancrage.identifiant_entree,
                ancrage.hash_tete,
            )
        except Exception:
            logger.exception("Échec d'ancrage; nouvelle tentative dans %s s", intervalle)
        time.sleep(intervalle)


if __name__ == "__main__":
    raise SystemExit(main())
