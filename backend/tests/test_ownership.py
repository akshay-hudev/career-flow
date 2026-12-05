"""User B must never read or change user A's data. Every case answers 404
(not 403) so resource IDs cannot be probed."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def two_users(
    client: TestClient,
    register: Callable[..., dict[str, str]],
    upload: Callable[[dict[str, str]], dict[str, Any]],
) -> dict[str, Any]:
    alice = register("alice@example.com")
    bob = register("bob@example.com")
    resume = upload(alice)
    saved = client.post(
        "/api/v1/jobs/save",
        json={"job_external_id": "demo-1", "title": "Backend Engineer", "resume_id": resume["id"]},
        headers=alice,
    )
    assert saved.status_code == 201
    return {"alice": alice, "bob": bob, "resume_id": resume["id"], "job_id": saved.json()["id"]}


def test_cannot_read_or_delete_another_users_resume(
    client: TestClient, two_users: dict[str, Any]
) -> None:
    bob, rid = two_users["bob"], two_users["resume_id"]
    assert client.get(f"/api/v1/resume/{rid}", headers=bob).status_code == 404
    assert client.delete(f"/api/v1/resume/{rid}", headers=bob).status_code == 404
    assert client.get("/api/v1/resume/list", headers=bob).json() == []
    # Still there for the owner.
    assert client.get(f"/api/v1/resume/{rid}", headers=two_users["alice"]).status_code == 200


def test_cannot_use_another_users_resume_anywhere(
    client: TestClient, two_users: dict[str, Any]
) -> None:
    bob, rid = two_users["bob"], two_users["resume_id"]
    search = client.post(
        "/api/v1/jobs/search", json={"query": "python", "resume_id": rid}, headers=bob
    )
    advice = client.post(
        "/api/v1/match/advice",
        json={
            "resume_id": rid,
            "job_title": "Dev",
            "job_description": "Python developer role " * 3,
        },
        headers=bob,
    )
    questions = client.post(
        "/api/v1/interview/questions", json={"resume_id": rid, "job_title": "Dev"}, headers=bob
    )
    save = client.post(
        "/api/v1/jobs/save",
        json={"job_external_id": "demo-2", "title": "Dev", "resume_id": rid},
        headers=bob,
    )
    assert [r.status_code for r in (search, advice, questions, save)] == [404, 404, 404, 404]


def test_cannot_change_another_users_saved_job(
    client: TestClient, two_users: dict[str, Any]
) -> None:
    bob, jid = two_users["bob"], two_users["job_id"]
    assert (
        client.patch(
            f"/api/v1/jobs/saved/{jid}/status", json={"status": "applied"}, headers=bob
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/jobs/saved/{jid}", headers=bob).status_code == 404
    assert client.get("/api/v1/jobs/saved", headers=bob).json() == []
    owner_view = client.get("/api/v1/jobs/saved", headers=two_users["alice"]).json()
    assert [job["status"] for job in owner_view] == ["saved"]
