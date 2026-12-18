"""Migration non destructive de la table demande_validation (F5).

Depuis le dossier backend :
    python -m app.stockage.migration_f5          # aperçu seulement
    python -m app.stockage.migration_f5 --apply  # applique les ajouts

Les colonnes ajoutées sont nullable afin de préserver les demandes historiques
créées par Aya. Aucune ligne n'est supprimée ou réécrite.
"""

import argparse

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.engine import Engine

from .database import DemandeValidation, engine


def migrer(*, appliquer: bool = False, bind: Engine = engine) -> list[str]:
    if bind.dialect.name not in {"sqlite", "postgresql"}:
        raise RuntimeError(f"Dialecte non pris en charge: {bind.dialect.name}")

    messages: list[str] = []
    with bind.begin() as connection:
        inspecteur = sa_inspect(connection)
        table = DemandeValidation.__tablename__
        if not inspecteur.has_table(table):
            fondamentales_absentes = {"agent", "preuve"} - {
                nom for nom in ("agent", "preuve") if inspecteur.has_table(nom)
            }
            if fondamentales_absentes:
                raise RuntimeError(
                    "Schéma de base non initialisé (tables absentes: "
                    + ", ".join(sorted(fondamentales_absentes))
                    + "). Démarrez l'application pour créer le schéma initial avant la migration F5."
                )
            messages.append(f"Créer la table {table} avec le modèle F5 complet")
            if appliquer:
                DemandeValidation.__table__.create(connection, checkfirst=True)
            return messages

        presentes = {col["name"] for col in inspecteur.get_columns(table)}
        coeur = {
            "id",
            "preuve_id",
            "demandeur_id",
            "validateur_id",
            "destinataire_id",
            "type_demande",
            "statut",
            "date_demande",
        }
        manquantes_coeur = coeur - presentes
        if manquantes_coeur:
            raise RuntimeError(
                "Schéma demande_validation non reconnu; colonnes cœur absentes: "
                + ", ".join(sorted(manquantes_coeur))
            )

        for colonne in DemandeValidation.__table__.columns:
            if colonne.name in presentes:
                continue
            if colonne.name in coeur:
                continue
            type_sql = colonne.type.compile(dialect=connection.dialect)
            identifiant = connection.dialect.identifier_preparer.quote(colonne.name)
            messages.append(
                f"Ajouter {table}.{colonne.name} {type_sql} NULL (conserver les lignes)"
            )
            if appliquer:
                connection.exec_driver_sql(
                    f"ALTER TABLE {connection.dialect.identifier_preparer.quote(table)} "
                    f"ADD COLUMN {identifiant} {type_sql} NULL"
                )

        if appliquer:
            for index in DemandeValidation.__table__.indexes:
                index.create(connection, checkfirst=True)
        else:
            messages.append("Vérifier/créer les index définis par le modèle F5")

    return messages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="appliquer la migration additive"
    )
    args = parser.parse_args()
    print("Application de la migration F5" if args.apply else "Aperçu de la migration F5")
    for message in migrer(appliquer=args.apply):
        print(f"- {message}")
    if not args.apply:
        print("Aucune modification effectuée. Ajouter --apply pour exécuter.")


if __name__ == "__main__":
    main()
