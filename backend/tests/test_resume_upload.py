from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.tests.conftest import make_settings
from backend.tests.helpers import FakeLLM, make_pdf


def _post(client: TestClient, headers: dict[str, str], data: bytes, name: str = "cv.pdf") -> Any:
    return client.post(
        "/api/v1/resume/upload", files={"file": (name, data, "application/pdf")}, headers=headers
    )


def test_upload_parses_skills_and_score(
    client: TestClient, auth: dict[str, str], resume_pdf: bytes, fake_llm: FakeLLM
) -> None:
    fake_llm.script(
        "resume_summary", {"summary": "Backend engineer focused on Python APIs and PostgreSQL."}
    )
    res = _post(client, auth, resume_pdf)
    assert res.status_code == 201
    body = res.json()
    assert {"Python", "FastAPI", "PostgreSQL", "Docker"} <= set(body["parsed_data"]["skills"])
    assert body["parsed_data"]["experience_years"] == 3.0
    assert 0 < body["completeness_score"] <= 100
    assert body["degraded"] is False
    assert body["parsed_data"]["summary"].startswith("Backend engineer focused")


def test_llm_failure_is_reported_not_hidden(
    client: TestClient, auth: dict[str, str], resume_pdf: bytes
) -> None:
    # FakeLLM fails unscripted operations.
    body = _post(client, auth, resume_pdf).json()
    assert body["degraded"] is True
    assert body["notice"]
    # Falls back to the resume's own SUMMARY section, not invented text.
    assert body["parsed_data"]["summary"] == (
        "Backend developer with 3 years of experience building Python services."
    )


def test_rejects_non_pdf_bytes_even_with_pdf_name(client: TestClient, auth: dict[str, str]) -> None:
    res = _post(client, auth, b"MZ\x90\x00 definitely an executable", name="resume.pdf")
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "unsupported_media_type"


def test_rejects_pdf_without_text_layer(client: TestClient, auth: dict[str, str]) -> None:
    res = _post(client, auth, make_pdf([]))
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "unreadable_pdf"


def test_rejects_corrupt_pdf(client: TestClient, auth: dict[str, str]) -> None:
    res = _post(client, auth, b"%PDF-1.4\n garbage that is not a pdf body")
    assert res.status_code == 422


def test_rejects_file_over_the_size_cap(migrated_db: str, resume_pdf: bytes) -> None:
    # Cap below the fixture PDF's size: the endpoint's streaming check fires
    # (the request itself is within the middleware's multipart allowance).
    app = create_app(make_settings(MAX_UPLOAD_BYTES=1024), llm=FakeLLM())
    with TestClient(app) as c:
        token = c.post(
            "/api/v1/auth/register",
            json={"email": "big@example.com", "name": "B", "password": "long-enough-pw"},
        ).json()["access_token"]
        res = _post(c, {"Authorization": f"Bearer {token}"}, resume_pdf + b"%" * 2048)
        assert res.status_code == 413
        assert res.json()["error"]["code"] == "payload_too_large"


def test_rejects_huge_body_before_parsing(client: TestClient, auth: dict[str, str]) -> None:
    res = _post(client, auth, b"%PDF-" + b"0" * (6 * 1024 * 1024))
    assert res.status_code == 413


def test_filename_is_sanitised(client: TestClient, auth: dict[str, str], resume_pdf: bytes) -> None:
    res = _post(client, auth, resume_pdf, name="../../etc/<script>cv.pdf")
    assert res.json()["filename"] == "_script_cv.pdf"


def test_list_is_newest_first_and_delete_keeps_saved_jobs(
    client: TestClient, auth: dict[str, str], upload: Callable[[dict[str, str]], dict[str, Any]]
) -> None:
    first, second = upload(auth), upload(auth)
    listed = client.get("/api/v1/resume/list", headers=auth).json()
    assert [r["id"] for r in listed] == [second["id"], first["id"]]

    saved = client.post(
        "/api/v1/jobs/save",
        json={"job_external_id": "demo-1", "title": "Backend Engineer", "resume_id": first["id"]},
        headers=auth,
    )
    assert saved.status_code == 201
    # Used to fail with a foreign-key violation; now the job stays on the board.
    assert client.delete(f"/api/v1/resume/{first['id']}", headers=auth).status_code == 204
    board = client.get("/api/v1/jobs/saved", headers=auth).json()
    assert [job["job_external_id"] for job in board] == ["demo-1"]
