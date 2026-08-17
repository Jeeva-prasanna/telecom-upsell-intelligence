"""SQLAlchemy engine/session. Works against MySQL or SQLite from one URL."""

from __future__ import annotations

import logging
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

DATABASE_URL = settings.resolved_database_url()
_engine_kwargs: dict = {"pool_pre_ping": True, "pool_size": 20,
                       "max_overflow": 10, "pool_recycle": 1800, "future": True}

engine = create_engine(DATABASE_URL, **_engine_kwargs)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False,
                            expire_on_commit=False, class_=Session)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency - one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        # Guarantee that a failed batch cannot leave a partially flushed
        # transaction attached to a pooled connection.
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    from app.models import entities  # noqa: F401  (register mappers)
    Base.metadata.create_all(bind=engine)
    logger.info("Database ready at %s",
                DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL)


def analyze() -> None:
    """
    Refresh MySQL optimiser statistics after high-volume writes.
    """
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text("ANALYZE TABLE customers, customer_predictions, "
                          "outreach_records, contact_state"))
    logger.info("Optimiser statistics refreshed")


def db_flavour() -> str:
    return "mysql"
