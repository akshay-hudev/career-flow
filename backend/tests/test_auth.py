"""Authentication against the real dependency chain (no auth overrides)."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend.services.auth_service import create_access_token
from backend.tests.conftest import TEST_DATABASE_URL

SECRET = "test-secret-key-that-is-long-enough-1234567890"


def test_register_returns_working_token(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "New.User@Example.com", "name": " New User ", "password": "s3cure-pass"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["user"]["email"] == "new.user@example.com"  # normalised
    assert body["user"]["name"] == "New User"
    assert body["expires_in"] == 24 * 60 * 60
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "new.user@example.com"


def test_duplicate_email_is_409_case_insensitive(
    client: TestClient, register: Callable[..., dict[str, str]]
) -> None:
    register("dup@example.com")
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "DUP@example.com", "name": "X", "password": "another-pass"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "conflict"


def test_login_success_and_failures_share_one_message(
    client: TestClient, register: Callable[..., dict[str, str]]
) -> None:
    register("login@example.com", "right-password")
    ok = client.post(
        "/api/v1/auth/login", json={"email": "LOGIN@example.com", "password": "right-password"}
    )
    assert ok.status_code == 200
    wrong = client.post(
        "/api/v1/auth/login", json={"email": "login@example.com", "password": "wrong-password"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": "right-password"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_validation_errors_do_not_echo_the_password(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "a@example.com", "name": "A", "password": "short7!"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["details"][0]["field"] == "password"
    assert "short7!" not in res.text


def test_missing_token_is_401(client: TestClient) -> None:
    res = client.get("/api/v1/resume/list")
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


def test_malformed_token_is_401(client: TestClient) -> None:
    res = client.get("/api/v1/resume/list", headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401


def test_expired_token_is_401(client: TestClient, auth: dict[str, str]) -> None:
    expired = create_access_token(1, SECRET, ttl_minutes=-1)
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


def test_token_signed_with_another_key_is_401(client: TestClient, auth: dict[str, str]) -> None:
    forged = create_access_token(1, "some-other-secret-that-is-also-long-0000", ttl_minutes=60)
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert res.status_code == 401


def test_token_of_deleted_user_is_401(client: TestClient, auth: dict[str, str]) -> None:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users"))
    engine.dispose()
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_legacy_passwordless_account_cannot_sign_in(client: TestClient) -> None:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (email, name) VALUES ('legacy@example.com', 'L')"))
    engine.dispose()
    res = client.post(
        "/api/v1/auth/login", json={"email": "legacy@example.com", "password": "anything-at-all"}
    )
    assert res.status_code == 401


def test_removed_endpoints_are_gone(client: TestClient, auth: dict[str, str]) -> None:
    # POST /users let any signed-in user create password-less accounts for any e-mail.
    assert (
        client.post(
            "/api/v1/users/", json={"email": "x@y.z", "name": "x"}, headers=auth
        ).status_code
        == 404
    )
    assert client.post("/api/v1/agent/run", headers=auth).status_code == 404
