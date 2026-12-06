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
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.pool import StaticPool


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
    cle_publique: Mapped[bytes] = mapped_column(LargeBinary)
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
    expire_a: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilise: Mapped[bool] = mapped_column(Boolean, default=False)


class Preuve(Base):
    """Métadonnées d'une preuve; le contenu reste dans le fichier chiffré."""

    __tablename__ = "preuve"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    nom_fichier: Mapped[str] = mapped_column(String(255))
    depose_par: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    detenteur_actuel: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent.id"), index=True
    )
    hash_sha256: Mapped[str] = mapped_column(String(64))
    chemin_fichier_chiffre: Mapped[str] = mapped_column(String(500), unique=True)
    cle_enveloppee: Mapped[bytes] = mapped_column(LargeBinary)
    iv: Mapped[bytes] = mapped_column(LargeBinary)
    iv_cle: Mapped[bytes] = mapped_column(LargeBinary)
    statut: Mapped[str] = mapped_column(String(20), default="INTEGRE")
    date_depot: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class DemandeValidation(Base):
    """Schéma du F5; les routes de transfert/export restent à Ayoub."""

    __tablename__ = "demande_validation"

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
if _url.startswith("sqlite"):
    # TestClient exécute les routes dans un thread différent du test.
    _engine_options["connect_args"] = {"check_same_thread": False}
    if _url.endswith("://"):
        _engine_options["poolclass"] = StaticPool

engine = create_engine(_url, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """Crée les tables du prototype si elles n'existent pas encore."""

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for role_id, nom in (
            (1, "DEPOSANT"),
            (2, "ENQUETEUR"),
            (3, "ADMINISTRATEUR"),
            (4, "AUDITEUR"),
        ):
            if db.get(Role, role_id) is None:
                db.add(Role(id=role_id, nom=nom))
        db.commit()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
