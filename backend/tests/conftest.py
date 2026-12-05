"""Shared fixtures.

Integration tests run against a real PostgreSQL database whose schema is
built by ``alembic upgrade head`` (not ``create_all``), so the migrations are
exercised on every run. Set TEST_DATABASE_URL to point at a disposable
database; its ``public`` schema is dropped and recreated.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from alembic import command
from backend.config import Settings, normalize_database_url
from backend.main import create_app
from backend.tests.helpers import FakeLLM, make_pdf

TEST_DATABASE_URL = normalize_database_url(
    os.environ.get(
        "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:55432/careerflow_test"
    )
)
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PYTHON_RESUME_LINES = [
    "Asha Rao",
    "SUMMARY",
    "Backend developer with 3 years of experience building Python services.",
    "SKILLS",
    "Python, FastAPI, Django, PostgreSQL, Docker, Redis, pytest, REST APIs",
    "EXPERIENCE",
    "Software Engineer, Example Technologies Pvt Ltd",
    "Built async Python APIs with FastAPI and PostgreSQL; Docker deployments on AWS.",
    "EDUCATION",
    "B.Tech in Computer Science, Example Institute of Technology",
]


def alembic_config(url: str) -> Config:
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["url_overridden"] = True
    cfg.attributes["configure_logger"] = False
    return cfg


def reset_schema(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> str:
    reset_schema(TEST_DATABASE_URL)
    command.upgrade(alembic_config(TEST_DATABASE_URL), "head")
    return TEST_DATABASE_URL


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "APP_ENV": "test",
        "DATABASE_URL": TEST_DATABASE_URL,
        "SECRET_KEY": "test-secret-key-that-is-long-enough-1234567890",
        "JOB_PROVIDER": "demo",
        "RATE_LIMIT_ENABLED": False,
        "BCRYPT_ROUNDS": 4,
        "LOG_JSON": False,
        "LOG_LEVEL": "WARNING",
        "REDIS_URL": None,
        "GEMINI_API_KEY": None,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture()
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture()
def settings(migrated_db: str) -> Settings:
    return make_settings()


@pytest.fixture()
def client(settings: Settings, fake_llm: FakeLLM) -> Iterator[TestClient]:
    app = create_app(settings, llm=fake_llm)
    with TestClient(app) as test_client:
        yield test_client
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, resumes, saved_jobs RESTART IDENTITY CASCADE"))
    engine.dispose()


@pytest.fixture()
def register(client: TestClient) -> Callable[..., dict[str, str]]:
    """Create a user through the real API and return auth headers for them."""

    def _register(
        email: str = "asha@example.com", password: str = "correct-horse-1"
    ) -> dict[str, str]:
        res = client.post(
            "/api/v1/auth/register", json={"email": email, "name": "Asha", "password": password}
        )
        assert res.status_code == 201, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return _register


@pytest.fixture()
def auth(register: Callable[..., dict[str, str]]) -> dict[str, str]:
    return register()


@pytest.fixture()
def resume_pdf() -> bytes:
    return make_pdf(PYTHON_RESUME_LINES)


@pytest.fixture()
def upload(client: TestClient, resume_pdf: bytes) -> Callable[[dict[str, str]], dict[str, Any]]:
    def _upload(headers: dict[str, str]) -> dict[str, Any]:
        res = client.post(
            "/api/v1/resume/upload",
            files={"file": ("cv.pdf", resume_pdf, "application/pdf")},
            headers=headers,
        )
        assert res.status_code == 201, res.text
        body: dict[str, Any] = res.json()
        return body

    return _upload
