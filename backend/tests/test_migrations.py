"""Migrations are tested against PostgreSQL: model/migration drift, a full
down/up round trip, and the data fixes in 002 on realistic legacy rows."""

from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command
from backend.database import Base
from backend.models import models  # noqa: F401
from backend.tests.conftest import TEST_DATABASE_URL, alembic_config


def test_models_match_migrations(migrated_db: str) -> None:
    engine = create_engine(migrated_db)
    with engine.connect() as conn:
        diff = compare_metadata(
            MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata
        )
    engine.dispose()
    assert diff == []


@pytest.fixture()
def scratch_db() -> Iterator[str]:
    """A separate database so these tests can move the schema up and down."""
    url = make_url(TEST_DATABASE_URL)
    name = f"{url.database}_migrations"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    yield url.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


def test_002_cleans_legacy_data_and_round_trips(scratch_db: str) -> None:
    cfg = alembic_config(scratch_db)
    command.upgrade(cfg, "001_initial")
    engine = create_engine(scratch_db)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, name) VALUES (1, 'Mixed@Case.com', 'A')"))
        conn.execute(
            text(
                "INSERT INTO resumes (id, user_id, filename, raw_text, ats_score, embedding_json) VALUES (1, 1, 'cv.pdf', 'text', 55, '[0.1]')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO saved_jobs (user_id, resume_id, job_external_id, title, match_score) VALUES "
                "(1, 1, 'j1', 'first', 71.8), (1, 1, 'j1', 'duplicate', 70.0), (1, NULL, NULL, 'no id', NULL)"
            )
        )
        conn.execute(text("INSERT INTO job_searches (user_id, query) VALUES (1, 'python')"))

    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT id, job_external_id, title, match_score, status FROM saved_jobs ORDER BY id"
            )
        ).all()
        assert [(r.job_external_id, r.title) for r in rows] == [
            ("j1", "first"),
            ("legacy-3", "no id"),
        ]
        assert all(r.match_score is None and r.status == "saved" for r in rows)
        assert conn.execute(text("SELECT email FROM users")).scalar() == "mixed@case.com"
        assert conn.execute(text("SELECT completeness_score FROM resumes")).scalar() == 55
        assert conn.execute(text("SELECT to_regclass('job_searches')")).scalar() is None
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO saved_jobs (user_id, job_external_id, title) VALUES (1, 'j1', 'again')"
            )
        )
    with engine.begin() as conn:  # ON DELETE SET NULL keeps the saved job
        conn.execute(text("DELETE FROM resumes WHERE id = 1"))
        assert (
            conn.execute(text("SELECT count(*) FROM saved_jobs WHERE resume_id IS NULL")).scalar()
            == 2
        )
    with engine.begin() as conn:  # ON DELETE CASCADE removes a user's data
        conn.execute(text("DELETE FROM users WHERE id = 1"))
        assert conn.execute(text("SELECT count(*) FROM saved_jobs")).scalar() == 0

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine.dispose()
