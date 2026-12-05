from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from backend.schemas.jobs import JobPosting
from backend.services.job_search import JobProviderError, JobQuery


def test_search_without_resume_is_unranked_and_labelled_demo(
    client: TestClient, auth: dict[str, str]
) -> None:
    res = client.post("/api/v1/jobs/search", json={"query": "python developer"}, headers=auth)
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "demo"
    assert body["ranked"] is False
    assert all(job["match_score"] is None for job in body["jobs"])
    assert all(job["job_url"] is None for job in body["jobs"])  # no fake links


def test_search_with_resume_ranks_by_similarity(
    client: TestClient, auth: dict[str, str], upload: Callable[[dict[str, str]], dict[str, Any]]
) -> None:
    resume = upload(auth)
    body = client.post(
        "/api/v1/jobs/search",
        json={"query": "engineer", "resume_id": resume["id"], "results": 10},
        headers=auth,
    ).json()
    assert body["ranked"] is True
    scores = [job["match_score"] for job in body["jobs"]]
    assert scores == sorted(scores, reverse=True)
    top = body["jobs"][0]
    assert top["title"] == "Backend Engineer (Python)"
    assert {"Python", "FastAPI", "PostgreSQL"} <= set(top["matched_skills"])
    java = next(job for job in body["jobs"] if job["title"] == "Java Developer")
    assert "Java" in java["missing_skills"]
    assert top["match_score"] > 2 * java["match_score"]


def test_cache_key_includes_result_count(client: TestClient, auth: dict[str, str]) -> None:
    first = client.post(
        "/api/v1/jobs/search", json={"query": "python", "results": 3}, headers=auth
    ).json()
    again = client.post(
        "/api/v1/jobs/search", json={"query": " Python ", "results": 3}, headers=auth
    ).json()
    bigger = client.post(
        "/api/v1/jobs/search", json={"query": "python", "results": 8}, headers=auth
    ).json()
    assert (first["cached"], again["cached"], bigger["cached"]) == (False, True, False)
    assert (first["total"], bigger["total"]) == (3, 8)  # the old key would have truncated to 3


def test_provider_failure_is_503_not_fake_jobs(client: TestClient, auth: dict[str, str]) -> None:
    class Broken:
        name = "adzuna"

        async def search(self, query: JobQuery) -> list[JobPosting]:
            raise JobProviderError("down")

    client.app.state.job_search.provider = Broken()  # type: ignore[attr-defined]
    res = client.post("/api/v1/jobs/search", json={"query": "python"}, headers=auth)
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "job_provider_unavailable"


def test_search_validation(client: TestClient, auth: dict[str, str]) -> None:
    assert client.post("/api/v1/jobs/search", json={"query": "a"}, headers=auth).status_code == 422
    assert (
        client.post(
            "/api/v1/jobs/search", json={"query": "python", "results": 51}, headers=auth
        ).status_code
        == 422
    )


def test_save_duplicate_is_409_via_unique_constraint(
    client: TestClient, auth: dict[str, str]
) -> None:
    payload = {"job_external_id": "demo-1", "title": "Backend Engineer", "match_score": 42.5}
    assert client.post("/api/v1/jobs/save", json=payload, headers=auth).status_code == 201
    dup = client.post("/api/v1/jobs/save", json=payload, headers=auth)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "already_saved"
    assert len(client.get("/api/v1/jobs/saved", headers=auth).json()) == 1


def test_save_rejects_bad_values(client: TestClient, auth: dict[str, str]) -> None:
    base = {"job_external_id": "x1", "title": "T"}
    assert (
        client.post(
            "/api/v1/jobs/save", json={**base, "match_score": 140}, headers=auth
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/jobs/save", json={**base, "job_url": "javascript:alert(1)"}, headers=auth
        ).status_code
        == 422
    )


def test_status_flow_and_filter(client: TestClient, auth: dict[str, str]) -> None:
    job = client.post(
        "/api/v1/jobs/save", json={"job_external_id": "demo-3", "title": "Frontend"}, headers=auth
    ).json()
    client.post(
        "/api/v1/jobs/save", json={"job_external_id": "demo-4", "title": "Data"}, headers=auth
    )
    updated = client.patch(
        f"/api/v1/jobs/saved/{job['id']}/status",
        json={"status": "applied", "notes": "Referred"},
        headers=auth,
    ).json()
    assert (
        updated["status"] == "applied" and updated["applied_at"] and updated["notes"] == "Referred"
    )
    applied = client.get("/api/v1/jobs/saved", params={"status": "applied"}, headers=auth).json()
    assert [j["id"] for j in applied] == [job["id"]]
    assert (
        client.get("/api/v1/jobs/saved", params={"status": "bogus"}, headers=auth).status_code
        == 422
    )
    bad = client.patch(
        f"/api/v1/jobs/saved/{job['id']}/status", json={"status": "hired"}, headers=auth
    )
    assert bad.status_code == 422


def test_delete_saved_job(client: TestClient, auth: dict[str, str]) -> None:
    job = client.post(
        "/api/v1/jobs/save", json={"job_external_id": "demo-5", "title": "X"}, headers=auth
    ).json()
    assert client.delete(f"/api/v1/jobs/saved/{job['id']}", headers=auth).status_code == 204
    assert client.delete(f"/api/v1/jobs/saved/{job['id']}", headers=auth).status_code == 404
