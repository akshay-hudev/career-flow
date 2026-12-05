import httpx
import pytest
import respx

from backend.services.job_search import AdzunaProvider, JobProviderError, JobQuery

URL = "https://api.adzuna.com/v1/api/jobs/in/search/1"
RAW = {
    "id": 4801,
    "title": "<strong>Python</strong> Developer &amp; SRE",
    "company": {"display_name": "Acme"},
    "location": {"display_name": "Bengaluru, Karnataka"},
    "description": "Build <strong>Python</strong> services.",
    "salary_min": 900000,
    "salary_max": 0,
    "redirect_url": "https://www.adzuna.in/land/ad/4801",
    "created": "2026-11-30T10:00:00Z",
}


def provider(client: httpx.AsyncClient) -> AdzunaProvider:
    return AdzunaProvider(client, "id", "key", "in", max_attempts=2, backoff_seconds=0)


@respx.mock
async def test_normalises_and_strips_highlighting() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json={"results": [RAW]}))
    async with httpx.AsyncClient() as client:
        jobs = await provider(client).search(JobQuery("python", "India", 5))
    job = jobs[0]
    assert job.external_id == "4801"
    assert job.title == "Python Developer & SRE"
    assert job.description == "Build Python services."
    assert (job.salary_min, job.salary_max) == (900000.0, None)
    params = route.calls.last.request.url.params
    assert params["results_per_page"] == "5" and "where" not in params  # country-wide


@respx.mock
async def test_city_is_sent_as_where() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json={"results": []}))
    async with httpx.AsyncClient() as client:
        await provider(client).search(JobQuery("python", "Pune", 5))
    assert route.calls.last.request.url.params["where"] == "Pune"


@respx.mock
async def test_retries_server_errors_once() -> None:
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(502), httpx.Response(200, json={"results": [RAW]})]
    )
    async with httpx.AsyncClient() as client:
        jobs = await provider(client).search(JobQuery("python", "India", 5))
    assert len(jobs) == 1 and route.call_count == 2


@respx.mock
async def test_gives_up_after_bounded_retries() -> None:
    route = respx.get(URL).mock(side_effect=httpx.ConnectTimeout("timeout"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(JobProviderError):
            await provider(client).search(JobQuery("python", "India", 5))
    assert route.call_count == 2


@respx.mock
async def test_client_errors_are_not_retried() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(401, json={"error": "bad key"}))
    async with httpx.AsyncClient() as client:
        with pytest.raises(JobProviderError):
            await provider(client).search(JobQuery("python", "India", 5))
    assert route.call_count == 1
