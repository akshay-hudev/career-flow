import pytest
from pydantic import ValidationError

from backend.config import Settings, normalize_database_url

GOOD_SECRET = "x" * 48
DB = "postgresql://u:p@localhost/db"


def prod(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "APP_ENV": "production",
        "DATABASE_URL": DB,
        "SECRET_KEY": GOOD_SECRET,
        "CORS_ORIGINS": "https://app.example.com",
        "ADZUNA_APP_ID": "id",
        "ADZUNA_APP_KEY": "key",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_valid_production_config() -> None:
    settings = prod()
    assert settings.is_production
    assert settings.CORS_ORIGINS == ["https://app.example.com"]


def test_production_is_the_default_environment() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, DATABASE_URL=DB)  # type: ignore[call-arg]


@pytest.mark.parametrize("secret", [None, "", "short", "change-this-in-production"])
def test_production_rejects_weak_secrets(secret: str | None) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        prod(SECRET_KEY=secret)


@pytest.mark.parametrize("origins", ["", "*", "https://a.example.com,*"])
def test_production_rejects_missing_or_wildcard_cors(origins: str) -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        prod(CORS_ORIGINS=origins)


def test_production_adzuna_requires_keys_but_demo_does_not() -> None:
    with pytest.raises(ValidationError, match="ADZUNA"):
        prod(ADZUNA_APP_ID="", ADZUNA_APP_KEY="")
    assert prod(ADZUNA_APP_ID="", ADZUNA_APP_KEY="", JOB_PROVIDER="demo").JOB_PROVIDER == "demo"


def test_database_url_is_required() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(_env_file=None, APP_ENV="development")  # type: ignore[call-arg]


def test_development_generates_an_ephemeral_secret() -> None:
    a = Settings(_env_file=None, APP_ENV="development", DATABASE_URL=DB)  # type: ignore[call-arg]
    b = Settings(_env_file=None, APP_ENV="development", DATABASE_URL=DB)  # type: ignore[call-arg]
    assert len(a.secret_key) >= 48 and a.secret_key != b.secret_key
    assert a.CORS_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('["https://a.com", "https://b.com/"]', ["https://a.com", "https://b.com"]),
        ("https://a.com, https://b.com/", ["https://a.com", "https://b.com"]),
    ],
)
def test_cors_parsing(raw: str, expected: list[str]) -> None:
    assert prod(CORS_ORIGINS=raw).CORS_ORIGINS == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgres://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_database_url_normalisation(url: str, expected: str) -> None:
    assert normalize_database_url(url) == expected
