"""Accès à la base pour les preuves.

Les tables suivent le dictionnaire de données de la conception, section 3.
"""

import os
from collections.abc import Generator
from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    create_engine,
    func,
    inspect as sa_inspect,
    select,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from dotenv import load_dotenv

load_dotenv()


class Base(DeclarativeBase):
    pass


class Role(Base):
    """Rôles RBAC de la conception, section 3.1."""

    __tablename__ = "role"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    nom: Mapped[str] = mapped_column(String(30), unique=True)

    agents: Mapped[list["Agent"]] = relationship(back_populates="role")


class Agent(Base):
    """Personne habilitée, identifiée par un pseudonyme et une clé Ed25519."""

    __tablename__ = "agent"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pseudonyme: Mapped[str] = mapped_column(String(40), unique=True)
    role_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("role.id"))
    statut: Mapped[str] = mapped_column(String(15), default="EN_ENROLEMENT")
    # Une clé publique = un seul agent, même révoqué (F1, non-répudiation).
    cle_publique: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    date_fin_habilitation: Mapped[date | None] = mapped_column(Date, nullable=True)
    echecs_consecutifs: Mapped[int] = mapped_column(Integer, default=0)
    verrouille_jusqua: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    role: Mapped[Role] = relationship(back_populates="agents")
    gabarits: Mapped[list["GabaritBiometrique"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )


class GabaritBiometrique(Base):
    """Référence biométrique chiffrée; jamais d'image brute."""

    __tablename__ = "gabarit_biometrique"
    __table_args__ = (UniqueConstraint("agent_id", "modalite"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    modalite: Mapped[str] = mapped_column(String(10))
    gabarit_chiffre: Mapped[bytes] = mapped_column(LargeBinary)
    iv: Mapped[bytes] = mapped_column(LargeBinary)

    agent: Mapped[Agent] = relationship(back_populates="gabarits")


class DefiNonce(Base):
    """Défi anti-rejeu à usage unique."""

    __tablename__ = "defi_nonce"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    expire_a: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    utilise: Mapped[bool] = mapped_column(Boolean, default=False)


class Dossier(Base):
    """Périmètre d'accès explicite à un ensemble de preuves."""

    __tablename__ = "dossier"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    intitule: Mapped[str] = mapped_column(String(160))
    statut: Mapped[str] = mapped_column(String(20), default="ACTIF")
    cree_par: Mapped[str] = mapped_column(String(36), ForeignKey("agent.id"))
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class DossierAgent(Base):
    """Affectation explicite d'un agent au périmètre d'un dossier."""

    __tablename__ = "dossier_agent"
    __table_args__ = (Index("ix_dossier_agent_agent", "agent_id", "dossier_id"),)

    dossier_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dossier.id", ondelete="CASCADE"), primary_key=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id", ondelete="CASCADE"), primary_key=True
    )
    affecte_par: Mapped[str] = mapped_column(String(36), ForeignKey("agent.id"))
    affecte_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Preuve(Base):
    """Métadonnées d'une preuve; le contenu reste dans le fichier chiffré."""

    __tablename__ = "preuve"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dossier_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("dossier.id"), nullable=True, index=True
    )
    nom_fichier: Mapped[str] = mapped_column(String(255))
    depose_par: Mapped[str] = mapped_column(String(36))
    detenteur_actuel: Mapped[str] = mapped_column(String(36))
    hash_sha256: Mapped[str] = mapped_column(String(64))
    chemin_fichier_chiffre: Mapped[str] = mapped_column(String(500), unique=True)
    cle_enveloppee: Mapped[bytes] = mapped_column(LargeBinary)
    iv: Mapped[bytes] = mapped_column(LargeBinary)
    iv_cle: Mapped[bytes] = mapped_column(LargeBinary)
    statut: Mapped[str] = mapped_column(String(20), default="INTEGRE")
    date_depot: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class JournalAudit(Base):
    """Journal d'audit en ajout seul, chaîné par hash (voir F6)."""

    __tablename__ = "journal_audit"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent.id"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(50))
    ressource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hash_precedent: Mapped[str] = mapped_column(String(64))
    hash_entree: Mapped[str] = mapped_column(String(64))
    signature: Mapped[bytes] = mapped_column(LargeBinary)
    format_version: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    signature_key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AccesAlternatif(Base):
    """Identifiants de la méthode alternative (F8) : mot de passe + TOTP."""

    __tablename__ = "acces_alternatif"

    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), primary_key=True
    )
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    totp_secret_chiffre: Mapped[bytes] = mapped_column(LargeBinary)
    iv: Mapped[bytes] = mapped_column(LargeBinary)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    # Dernier pas TOTP (30 s) accepté pour cet agent : interdit le rejeu.
    dernier_pas_totp: Mapped[int | None] = mapped_column(Integer, nullable=True)


class DemandeAccesAlterne(Base):
    """Demande d'accès dégradé soumise à validation d'un second agent."""

    __tablename__ = "demande_acces_alterne"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    demandeur_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    validateur_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent.id"), nullable=True
    )
    statut: Mapped[str] = mapped_column(String(15), default="EN_ATTENTE")
    motif: Mapped[str] = mapped_column(String(255))
    date_demande: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    expire_a: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    date_decision: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    utilisations: Mapped[int] = mapped_column(Integer, default=0)
    quota_utilisations: Mapped[int] = mapped_column(Integer, default=1)


class DemandeValidation(Base):
    """Demande F5 de transfert ou d'export, compatible avec le schéma d'Aya."""

    __tablename__ = "demande_validation"
    __table_args__ = (
        Index("ix_demande_validation_statut_date", "statut", "date_demande"),
        Index("ix_demande_validation_demandeur_statut", "demandeur_id", "statut"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    preuve_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("preuve.id"), index=True
    )
    demandeur_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    validateur_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent.id"), nullable=True
    )
    destinataire_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent.id"), nullable=True
    )
    type_demande: Mapped[str] = mapped_column(String(15))
    statut: Mapped[str] = mapped_column(String(15), default="EN_ATTENTE")
    date_demande: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    # Champs ajoutés par F5. Ils restent NULL pour les lignes créées par le
    # schéma initial d'Aya jusqu'à l'application de la migration manuelle.
    motif: Mapped[str | None] = mapped_column(String(500), nullable=True)
    motif_refus: Mapped[str | None] = mapped_column(String(500), nullable=True)
    motif_echec: Mapped[str | None] = mapped_column(String(500), nullable=True)
    expire_a: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    date_approbation: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    date_execution: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


def _database_url() -> str:
    configured_url = os.getenv("DATABASE_URL")
    if configured_url:
        return configured_url
    db_host = os.getenv("DB_HOST")
    if db_host:
        user = os.getenv("POSTGRES_USER", "coffre_dev")
        password = os.getenv("POSTGRES_PASSWORD", "")
        database = os.getenv("POSTGRES_DB", "coffre_preuves")
        port = os.getenv("DB_PORT", "5432")
        return f"postgresql+psycopg://{user}:{password}@{db_host}:{port}/{database}"
    # Mode local de développement; PostgreSQL reste le mode Docker prévu.
    return "sqlite:///./coffre_preuves.db"


_url = _database_url()
_engine_options: dict[str, object] = {"pool_pre_ping": True}
if _url.startswith("postgresql"):
    # Le verrou consultatif protège la lecture de tête sous READ COMMITTED.
    _engine_options["isolation_level"] = "READ COMMITTED"
if _url.startswith("sqlite"):
    # TestClient exécute les routes dans un thread différent du test.
    _engine_options["connect_args"] = {"check_same_thread": False}
    if _url.endswith("://"):
        _engine_options["poolclass"] = StaticPool

engine = create_engine(_url, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _installer_protections_journal(connecteur: Engine | None = None) -> None:
    """Interdit les UPDATE/DELETE ordinaires, en laissant la migration classer
    une seule fois les métadonnées ajoutées aux anciennes lignes.
    """
    cible = connecteur or engine
    if cible.dialect.name == "sqlite":
        with cible.begin() as connexion:
            connexion.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS journal_audit_refuser_delete
                BEFORE DELETE ON journal_audit
                BEGIN
                    SELECT RAISE(ABORT, 'journal_audit is append-only');
                END
                """
            )
            connexion.exec_driver_sql(
                """
                CREATE TRIGGER IF NOT EXISTS journal_audit_refuser_update
                BEFORE UPDATE ON journal_audit
                WHEN NOT (
                    OLD.id IS NEW.id
                    AND OLD.agent_id IS NEW.agent_id
                    AND OLD.action IS NEW.action
                    AND OLD.ressource_id IS NEW.ressource_id
                    AND OLD.horodatage IS NEW.horodatage
                    AND OLD.hash_precedent IS NEW.hash_precedent
                    AND OLD.hash_entree IS NEW.hash_entree
                    AND OLD.signature IS NEW.signature
                    AND (
                        OLD.format_version IS NEW.format_version
                        OR (OLD.format_version IS NULL AND NEW.format_version IN (0, 1))
                    )
                    AND (
                        OLD.signature_key_id IS NEW.signature_key_id
                        OR (OLD.signature_key_id IS NULL AND NEW.signature_key_id IS NOT NULL)
                    )
                )
                BEGIN
                    SELECT RAISE(ABORT, 'journal_audit is append-only');
                END
                """
            )
    elif cible.dialect.name == "postgresql":
        with cible.begin() as connexion:
            connexion.exec_driver_sql(
                """
                CREATE OR REPLACE FUNCTION journal_audit_append_only_guard()
                RETURNS trigger AS $$
                BEGIN
                    IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
                        RAISE EXCEPTION 'journal_audit is append-only';
                    END IF;
                    IF OLD.id IS DISTINCT FROM NEW.id
                       OR OLD.agent_id IS DISTINCT FROM NEW.agent_id
                       OR OLD.action IS DISTINCT FROM NEW.action
                       OR OLD.ressource_id IS DISTINCT FROM NEW.ressource_id
                       OR OLD.horodatage IS DISTINCT FROM NEW.horodatage
                       OR OLD.hash_precedent IS DISTINCT FROM NEW.hash_precedent
                       OR OLD.hash_entree IS DISTINCT FROM NEW.hash_entree
                       OR OLD.signature IS DISTINCT FROM NEW.signature
                       OR NOT (
                           OLD.format_version IS NOT DISTINCT FROM NEW.format_version
                           OR (OLD.format_version IS NULL AND NEW.format_version IN (0, 1))
                       )
                       OR NOT (
                           OLD.signature_key_id IS NOT DISTINCT FROM NEW.signature_key_id
                           OR (OLD.signature_key_id IS NULL AND NEW.signature_key_id IS NOT NULL)
                       ) THEN
                        RAISE EXCEPTION 'journal_audit is append-only';
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql
                """
            )
            existe = connexion.exec_driver_sql(
                """SELECT EXISTS (
                    SELECT 1 FROM pg_trigger
                    WHERE tgname = 'journal_audit_append_only_guard_trigger'
                      AND tgrelid = 'journal_audit'::regclass
                      AND NOT tgisinternal
                )"""
            ).scalar_one()
            if not existe:
                connexion.exec_driver_sql(
                    """
                    CREATE TRIGGER journal_audit_append_only_guard_trigger
                    BEFORE UPDATE OR DELETE ON journal_audit
                    FOR EACH ROW EXECUTE FUNCTION journal_audit_append_only_guard()
                    """
                )
            existe_truncate = connexion.exec_driver_sql(
                """SELECT EXISTS (
                    SELECT 1 FROM pg_trigger
                    WHERE tgname = 'journal_audit_refuser_truncate_trigger'
                      AND tgrelid = 'journal_audit'::regclass
                      AND NOT tgisinternal
                )"""
            ).scalar_one()
            if not existe_truncate:
                connexion.exec_driver_sql(
                    """
                    CREATE TRIGGER journal_audit_refuser_truncate_trigger
                    BEFORE TRUNCATE ON journal_audit
                    FOR EACH STATEMENT EXECUTE FUNCTION journal_audit_append_only_guard()
                    """
                )
    else:
        raise RuntimeError(
            f"Protections append-only indisponibles pour {cible.dialect.name}."
        )


INDEX_CLE_PUBLIQUE_UNIQUE = "uq_agent_cle_publique"


def assurer_cle_publique_unique(moteur: Engine) -> None:
    """F1 : garantit en base qu'une clé publique n'appartient qu'à un seul agent.

    Les nouvelles bases ont déjà la contrainte (``unique=True`` sur le modèle).
    Pour une base créée avant, on ajoute un index unique ; si des doublons
    existent déjà, le démarrage est refusé avec la liste des agents concernés.
    """

    inspecteur = sa_inspect(moteur)
    deja_unique = any(
        contrainte.get("column_names") == ["cle_publique"]
        for contrainte in inspecteur.get_unique_constraints(Agent.__tablename__)
    ) or any(
        index.get("unique") and index.get("column_names") == ["cle_publique"]
        for index in inspecteur.get_indexes(Agent.__tablename__)
    )
    if deja_unique:
        return
    with moteur.begin() as connexion:
        doublons = connexion.execute(
            select(Agent.cle_publique, func.count())
            .group_by(Agent.cle_publique)
            .having(func.count() > 1)
        ).all()
        if doublons:
            agents = connexion.execute(
                select(Agent.pseudonyme).where(
                    Agent.cle_publique.in_([ligne[0] for ligne in doublons])
                )
            ).scalars()
            raise RuntimeError(
                "Clés publiques partagées par plusieurs agents (à corriger avant "
                "le démarrage) : " + ", ".join(sorted(agents))
            )
        connexion.execute(
            text(
                f"CREATE UNIQUE INDEX {INDEX_CLE_PUBLIQUE_UNIQUE} "
                f"ON {Agent.__tablename__} (cle_publique)"
            )
        )


def assurer_colonne_pas_totp(moteur: Engine) -> None:
    """Ajoute la colonne de suivi anti-rejeu TOTP aux bases F8 existantes."""
    colonnes = {
        colonne["name"]
        for colonne in sa_inspect(moteur).get_columns(AccesAlternatif.__tablename__)
    }
    if "dernier_pas_totp" in colonnes:
        return
    with moteur.begin() as connexion:
        connexion.execute(
            text(
                "ALTER TABLE acces_alternatif "
                "ADD COLUMN dernier_pas_totp INTEGER"
            )
        )


def assurer_colonne_dossier_preuve(moteur: Engine) -> None:
    """Migration additive : les preuves historiques restent sans dossier et donc invisibles aux opérateurs."""
    colonnes = {
        colonne["name"] for colonne in sa_inspect(moteur).get_columns(Preuve.__tablename__)
    }
    if "dossier_id" not in colonnes:
        with moteur.begin() as connexion:
            connexion.execute(
                text("ALTER TABLE preuve ADD COLUMN dossier_id VARCHAR(36) REFERENCES dossier(id)")
            )
    with moteur.begin() as connexion:
        connexion.execute(
            text("CREATE INDEX IF NOT EXISTS ix_preuve_dossier_id ON preuve (dossier_id)")
        )


def init_db() -> None:
    """Crée les tables du prototype si elles n'existent pas encore."""

    Base.metadata.create_all(bind=engine)
    assurer_colonne_dossier_preuve(engine)
    assurer_colonne_pas_totp(engine)
    # Index isolé (sans muter les métadonnées globales) pour les bases créées
    # avant l'ajout de la purge des nonces. SQLite et PostgreSQL acceptent
    # CREATE INDEX IF NOT EXISTS.
    with engine.begin() as connexion:
        connexion.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_defi_nonce_expire_a "
                f"ON {DefiNonce.__tablename__} (expire_a)"
            )
        )
    assurer_cle_publique_unique(engine)
    colonnes_demande = {
        colonne["name"]
        for colonne in sa_inspect(engine).get_columns(DemandeValidation.__tablename__)
    }
    attendues_demande = {colonne.name for colonne in DemandeValidation.__table__.columns}
    manquantes_demande = attendues_demande - colonnes_demande
    if manquantes_demande:
        raise RuntimeError(
            "Migration F5 requise pour demande_validation; colonnes absentes: "
            + ", ".join(sorted(manquantes_demande))
        )

    colonnes_journal = {
        colonne["name"]
        for colonne in sa_inspect(engine).get_columns(JournalAudit.__tablename__)
    }
    manquantes_journal = {"format_version", "signature_key_id"} - colonnes_journal
    if manquantes_journal:
        raise RuntimeError(
            "Migration explicite du journal requise; colonnes absentes: "
            + ", ".join(sorted(manquantes_journal))
        )

    # Les validateurs F5 utilisent les mêmes rôles RBAC que F2/F3/F4. Créer
    # seulement les définitions manquantes rend les installations fraîches
    # utilisables sans remplacer un rôle déjà provisionné.
    roles_attendus = (
        (1, "DEPOSANT"),
        (2, "ENQUETEUR"),
        (3, "ADMINISTRATEUR"),
        (4, "AUDITEUR"),
    )
    with SessionLocal() as db:
        for role_id, nom in roles_attendus:
            role_id_existant = db.get(Role, role_id)
            if role_id_existant is not None:
                if role_id_existant.nom != nom:
                    raise RuntimeError(
                        f"Rôle id={role_id} déjà utilisé par {role_id_existant.nom!r}; "
                        f"attendu {nom!r}"
                    )
                continue
            role_nom_existant = db.scalar(select(Role).where(Role.nom == nom))
            if role_nom_existant is None:
                db.add(Role(id=role_id, nom=nom))
        db.commit()
    _installer_protections_journal()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
