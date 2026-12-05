"""SQLAlchemy engine/session wiring.

The engine is created by the application factory from validated settings
(never at import time), so importing a module cannot open a connection or
crash on missing configuration. The schema is owned by Alembic migrations;
the app never calls ``create_all``.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Deterministic constraint names, so migrations can refer to them.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Database:
    def __init__(self, url: str, *, pool_size: int = 5, max_overflow: int = 5) -> None:
        self.engine: Engine = create_engine(
            url,
            pool_pre_ping=True,  # survive connections closed by Neon's autosuspend
            pool_recycle=300,
            pool_size=pool_size,
            max_overflow=max_overflow,
            connect_args={"connect_timeout": 10},
        )
        self.sessionmaker = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

    def ping(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    def dispose(self) -> None:
        self.engine.dispose()


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    database: Database = request.app.state.database
    session = database.sessionmaker()
    try:
        yield session
    finally:
        session.close()
