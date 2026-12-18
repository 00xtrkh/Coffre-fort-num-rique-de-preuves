import pytest
from sqlalchemy import create_engine, inspect, text

from app.stockage.migration_f5 import migrer


def test_migration_refuse_une_base_vide_sans_creation_partielle() -> None:
    engine = create_engine("sqlite://")
    with pytest.raises(RuntimeError, match="Schéma de base non initialisé"):
        migrer(appliquer=True, bind=engine)
    assert not inspect(engine).has_table("demande_validation")


def test_migration_aya_est_additive_et_preserve_les_lignes_historiques() -> None:
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE demande_validation (
                id VARCHAR(36) PRIMARY KEY,
                preuve_id VARCHAR(36) NOT NULL,
                demandeur_id VARCHAR(36) NOT NULL,
                validateur_id VARCHAR(36),
                destinataire_id VARCHAR(36),
                type_demande VARCHAR(15) NOT NULL,
                statut VARCHAR(15) NOT NULL,
                date_demande DATETIME NOT NULL
            )
            """
        )
        connection.execute(
            text(
                "INSERT INTO demande_validation "
                "(id, preuve_id, demandeur_id, validateur_id, destinataire_id, "
                "type_demande, statut, date_demande) VALUES "
                "('ancienne', 'p-1', 'a-1', NULL, NULL, 'EXPORT', 'EN_ATTENTE', '2026-01-01')"
            )
        )

    apercu = migrer(bind=engine)
    assert any("motif" in message for message in apercu)
    assert "motif" not in {col["name"] for col in inspect(engine).get_columns("demande_validation")}

    migrer(appliquer=True, bind=engine)
    colonnes = {col["name"] for col in inspect(engine).get_columns("demande_validation")}
    assert {"motif", "motif_refus", "motif_echec", "expire_a", "date_approbation", "date_execution"} <= colonnes
    assert inspect(engine).get_indexes("demande_validation")
    with engine.connect() as connection:
        ligne = connection.execute(text("SELECT id, statut, motif FROM demande_validation")).one()
    assert ligne.id == "ancienne"
    assert ligne.statut == "EN_ATTENTE"
    assert ligne.motif is None
