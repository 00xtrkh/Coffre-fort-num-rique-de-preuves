"""Accès à la base pour les preuves.

Les tables suivent le dictionnaire de données de la conception, section 3.
"""

import os
from collections.abc import Generator
from datetime import datetime, timezone

from sqlalchemy import DateTime, LargeBinary, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


class Preuve(Base):
    """Métadonnées d'une preuve; le contenu reste dans le fichier chiffré."""

    __tablename__ = "preuve"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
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


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
