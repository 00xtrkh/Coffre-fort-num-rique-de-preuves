from sqlalchemy import select

from app.stockage.database import (
    Base,
    DemandeValidation,
    Role,
    SessionLocal,
    init_db,
)


def test_schema_complet_et_roles_de_base() -> None:
    """Socle Aya : les tables de conception et les rôles sont disponibles."""

    init_db()
    tables_attendues = {
        "role",
        "agent",
        "gabarit_biometrique",
        "defi_nonce",
        "preuve",
        "demande_validation",
        "journal_audit",
    }
    assert tables_attendues.issubset(Base.metadata.tables)

    with SessionLocal() as db:
        roles = set(db.execute(select(Role.nom)).scalars())
    assert roles >= {"DEPOSANT", "ENQUETEUR", "ADMINISTRATEUR", "AUDITEUR"}
    assert DemandeValidation.__tablename__ == "demande_validation"
