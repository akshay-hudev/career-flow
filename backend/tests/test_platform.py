"""Cross-cutting behaviour: health, readiness, errors, request IDs, CORS, rate limits."""

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.tests.conftest import make_settings
from backend.tests.helpers import FakeLLM


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"] == {"database": "ok", "cache": "in-process"}


def test_ready_is_503_when_database_is_down(migrated_db: str) -> None:
    app = create_app(make_settings(DATABASE_URL="postgresql://u:p@127.0.0.1:1/none"), llm=FakeLLM())
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200  # liveness does not depend on the DB
        res = c.get("/ready")
        assert res.status_code == 503
        assert res.json()["checks"]["database"] == "unavailable"


def test_request_id_is_echoed_or_generated(client: TestClient) -> None:
    assert (
        client.get("/health", headers={"X-Request-ID": "trace-12345678"}).headers["x-request-id"]
        == "trace-12345678"
    )
    generated = client.get("/health", headers={"X-Request-ID": "bad id with spaces"}).headers[
        "x-request-id"
    ]
    assert len(generated) == 32 and " " not in generated


def test_errors_share_one_shape(client: TestClient) -> None:
    res = client.get("/api/v1/nope", headers={"X-Request-ID": "trace-abcdefgh"})
    assert res.status_code == 404
    assert res.json() == {
        "error": {"code": "not_found", "message": "Not Found", "details": None},
        "request_id": "trace-abcdefgh",
    }


def test_unhandled_exception_is_a_generic_500(migrated_db: str) -> None:
    app = create_app(make_settings(), llm=FakeLLM())

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        res = c.get("/boom")
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in res.text
    assert res.headers["x-request-id"] == res.json()["request_id"]


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    def preflight(origin: str) -> dict[str, str]:
        return dict(
            client.options(
                "/api/v1/auth/login",
                headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
            ).headers
        )

    assert (
        preflight("http://localhost:5173").get("access-control-allow-origin")
        == "http://localhost:5173"
    )
    assert "access-control-allow-origin" not in preflight("https://evil.example")


def test_login_is_rate_limited_per_ip(migrated_db: str) -> None:
    app = create_app(make_settings(RATE_LIMIT_ENABLED=True), llm=FakeLLM())
    with TestClient(app) as c:
        body = {"email": "x@example.com", "password": "whatever-123"}
        codes = [c.post("/api/v1/auth/login", json=body).status_code for _ in range(11)]
        assert codes[:10] == [401] * 10
        assert codes[10] == 429
        limited = c.post("/api/v1/auth/login", json=body)
        assert int(limited.headers["retry-after"]) > 0
        assert limited.json()["error"]["code"] == "rate_limited"
