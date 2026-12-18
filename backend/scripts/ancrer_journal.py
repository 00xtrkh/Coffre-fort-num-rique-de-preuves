"""Crée manuellement un point d'ancrage signé du journal PostgreSQL.

Depuis le dépôt : ``docker compose exec backend python -m scripts.ancrer_journal``.
"""

from app.stockage.database import SessionLocal
from app.stockage.journal_db import ancrer_tete_periodiquement


def main() -> int:
    with SessionLocal() as db:
        ancrage = ancrer_tete_periodiquement(db)
    print(
        f"Ancrage {ancrage.sequence} créé/vérifié pour l'entrée "
        f"{ancrage.identifiant_entree or 'genesis'}: {ancrage.hash_tete}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
