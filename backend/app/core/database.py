from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def build_engine(config: Settings) -> Engine:
    db_engine = create_engine(
        config.database_url,
        isolation_level="READ COMMITTED",
        pool_pre_ping=True,
        pool_recycle=3600,
        pool_size=config.app_db_pool_size,
        max_overflow=config.app_db_max_overflow,
        pool_timeout=config.app_db_pool_timeout,
    )

    @event.listens_for(db_engine, "connect")
    def configure_utc(connection: Any, _: Any) -> None:
        # Keep server defaults (NOW, CURRENT_TIMESTAMP) UTC as well as Python timestamps.
        if db_engine.dialect.name == "mysql":
            with connection.cursor() as cursor:
                cursor.execute("SET time_zone = '+00:00'")
        elif db_engine.dialect.name == "postgresql":
            prior = connection.autocommit
            try:
                connection.autocommit = True
                with connection.cursor() as cursor:
                    cursor.execute("SET TIME ZONE 'UTC'")
            finally:
                connection.autocommit = prior

    return db_engine


engine = build_engine(settings)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
