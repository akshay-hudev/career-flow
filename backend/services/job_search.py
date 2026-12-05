"""Job listings from a provider, cached, with an explicit source label.

Providers:
- ``AdzunaProvider``: real listings from the Adzuna API. Failures raise
  ``JobProviderError`` (surfaced to the user as 503); they are never replaced
  with fake data.
- ``DemoProvider``: a fixed set of sample listings for local development and
  demos without API keys. Responses carry ``source="demo"`` and the UI labels
  them as samples.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import re
from dataclasses import asdict, dataclass
from typing import Protocol

import httpx
from pydantic import TypeAdapter, ValidationError

from backend.schemas.jobs import JobPosting, JobSource
from backend.services.cache import Cache

logger = logging.getLogger(__name__)

_POSTINGS = TypeAdapter(list[JobPosting])
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

# Locations that mean "anywhere in the country" for Adzuna's India endpoint.
_COUNTRY_WIDE = {"india", "anywhere", "all"}


class JobProviderError(Exception):
    pass


@dataclass(frozen=True)
class JobQuery:
    query: str
    location: str
    results: int
    page: int = 1

    def normalized(self) -> JobQuery:
        return JobQuery(
            query=_SPACE.sub(" ", self.query.strip().lower()),
            location=_SPACE.sub(" ", self.location.strip().lower()),
            results=self.results,
            page=self.page,
        )

    def cache_key(self, provider: str) -> str:
        """Key over EVERY parameter that changes the provider's answer."""
        payload = json.dumps(asdict(self.normalized()), sort_keys=True)
        digest = hashlib.sha256(payload.encode()).hexdigest()[:32]
        return f"jobs:v2:{provider}:{digest}"


@dataclass(frozen=True)
class JobSearchOutcome:
    jobs: list[JobPosting]
    source: JobSource
    cached: bool


class JobProvider(Protocol):
    name: JobSource

    async def search(self, query: JobQuery) -> list[JobPosting]: ...


def clean_text(value: object) -> str:
    """Strip the <strong> highlighting and HTML entities Adzuna returns."""
    if not isinstance(value, str):
        return ""
    return _SPACE.sub(" ", html.unescape(_TAG.sub("", value))).strip()


class AdzunaProvider:
    name: JobSource = "adzuna"
    BASE_URL = "https://api.adzuna.com/v1/api/jobs"

    def __init__(
        self,
        client: httpx.AsyncClient,
        app_id: str,
        app_key: str,
        country: str = "in",
        *,
        max_attempts: int = 2,
        backoff_seconds: float = 0.5,
    ) -> None:
        self._client = client
        self._app_id = app_id
        self._app_key = app_key
        self._country = country
        self._max_attempts = max_attempts
        self._backoff = backoff_seconds

    def _params(self, q: JobQuery) -> dict[str, str | int]:
        params: dict[str, str | int] = {
            "app_id": self._app_id,
            "app_key": self._app_key,
            "results_per_page": q.results,
            "what": q.query,
            "content-type": "application/json",
        }
        if q.location.strip().lower() not in _COUNTRY_WIDE:
            params["where"] = q.location
        return params

    @staticmethod
    def _normalize(raw: dict[str, object]) -> JobPosting:
        company = raw.get("company")
        location = raw.get("location")
        return JobPosting(
            external_id=str(raw.get("id")),
            title=clean_text(raw.get("title")) or "Untitled role",
            company=clean_text(company.get("display_name")) if isinstance(company, dict) else None,
            location=clean_text(location.get("display_name"))
            if isinstance(location, dict)
            else None,
            description=clean_text(raw.get("description")) or None,
            salary_min=raw.get("salary_min") or None,  # type: ignore[arg-type]
            salary_max=raw.get("salary_max") or None,  # type: ignore[arg-type]
            job_url=raw.get("redirect_url") or None,  # type: ignore[arg-type]
            posted_at=raw.get("created") or None,  # type: ignore[arg-type]
        )

    async def search(self, query: JobQuery) -> list[JobPosting]:
        url = f"{self.BASE_URL}/{self._country}/search/{query.page}"
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = await self._client.get(url, params=self._params(query))
                if response.status_code >= 500 or response.status_code == 429:
                    raise httpx.HTTPStatusError(
                        f"retryable status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                if response.status_code >= 400:
                    # Bad credentials or parameters: retrying will not help.
                    logger.error("adzuna_error", extra={"status": response.status_code})
                    raise JobProviderError(f"Adzuna rejected the request ({response.status_code}).")
                data = response.json()
                results = data.get("results", []) if isinstance(data, dict) else []
                return [self._normalize(item) for item in results if isinstance(item, dict)]
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                logger.warning(
                    "adzuna_retryable_error",
                    extra={"attempt": attempt, "error_type": type(exc).__name__},
                )
                if attempt == self._max_attempts:
                    raise JobProviderError("Adzuna is unavailable.") from exc
                await asyncio.sleep(self._backoff * attempt)
            except (ValueError, ValidationError) as exc:
                raise JobProviderError("Adzuna returned an unexpected response.") from exc
        raise JobProviderError("unreachable")  # pragma: no cover


_DEMO_JOBS: list[dict[str, str]] = [
    {"title": "Backend Engineer (Python)", "company": "Demo Fintech", "location": "Bengaluru",
     "description": "Build payment APIs in Python with FastAPI and PostgreSQL. Own services end "
                    "to end: design, testing with pytest, Docker deployments on AWS, and on-call. "
                    "Redis caching and async I/O experience is a plus."},
    {"title": "Java Developer", "company": "Demo Bank", "location": "Pune",
     "description": "Develop core banking services with Java, Spring Boot and Hibernate on "
                    "Oracle. Experience with Maven, JUnit and Kafka messaging required."},
    {"title": "Frontend Engineer (React)", "company": "Demo Commerce", "location": "Hyderabad",
     "description": "Build accessible storefront UI with React, TypeScript and Tailwind CSS. "
                    "Work with designers, write tests, and keep Core Web Vitals healthy."},
    {"title": "Data Engineer", "company": "Demo Analytics", "location": "Bengaluru",
     "description": "Design batch and streaming pipelines with Python, Spark, Airflow and Kafka. "
                    "Model data in PostgreSQL and a cloud warehouse on GCP."},
    {"title": "Machine Learning Engineer", "company": "Demo Health AI", "location": "Chennai",
     "description": "Train and deploy models with Python, PyTorch and scikit-learn. Build NLP "
                    "features, evaluate them offline, and serve them behind REST APIs with Docker."},
    {"title": "DevOps Engineer", "company": "Demo Cloud", "location": "Gurugram",
     "description": "Run Kubernetes clusters on AWS with Terraform. Own CI/CD pipelines, "
                    "observability and incident response. Linux and Bash scripting required."},
    {"title": "Full Stack Developer (Node.js)", "company": "Demo SaaS", "location": "Mumbai",
     "description": "Ship features across a Node.js and Express API and a React frontend. "
                    "MongoDB, Redis and REST API design experience expected."},
    {"title": "Android Developer", "company": "Demo Mobility", "location": "Noida",
     "description": "Build Android apps in Kotlin with Jetpack Compose. Integrate REST APIs, "
                    "write unit tests and ship through the Play Store."},
    {"title": "QA Automation Engineer", "company": "Demo Travel", "location": "Bengaluru",
     "description": "Automate UI and API tests with Python and Selenium, integrate them into "
                    "CI/CD with Git and Docker, and track quality metrics."},
    {"title": "Site Reliability Engineer (Go)", "company": "Demo Payments", "location": "Bengaluru",
     "description": "Improve reliability of Go microservices on Kubernetes. Define SLOs, build "
                    "tooling, and tune PostgreSQL and Redis under load."},
]  # fmt: skip


class DemoProvider:
    """Deterministic sample listings. No external calls; never presented as real."""

    name: JobSource = "demo"

    async def search(self, query: JobQuery) -> list[JobPosting]:
        terms = [t for t in re.findall(r"[a-z0-9+#.]+", query.query.lower()) if len(t) > 1]

        def relevance(job: dict[str, str]) -> int:
            text = f"{job['title']} {job['description']}".lower()
            return sum(term in text for term in terms)

        ranked = sorted(_DEMO_JOBS, key=relevance, reverse=True)
        location = query.location.strip()
        jobs = []
        for index, job in enumerate(ranked[: query.results]):
            jobs.append(
                JobPosting(
                    external_id=f"demo-{_DEMO_JOBS.index(job) + 1}",
                    title=job["title"],
                    company=job["company"],
                    location=job["location"]
                    if location.lower() in _COUNTRY_WIDE
                    else location.title(),
                    description=job["description"],
                    salary_min=float(800_000 + 150_000 * (index % 5)),
                    salary_max=float(1_400_000 + 200_000 * (index % 5)),
                    job_url=None,  # no fake links
                )
            )
        return jobs


class JobSearchService:
    def __init__(self, provider: JobProvider, cache: Cache, ttl_seconds: int) -> None:
        self.provider = provider
        self.cache = cache
        self.ttl = ttl_seconds

    async def search(self, query: JobQuery) -> JobSearchOutcome:
        key = query.cache_key(self.provider.name)
        cached = await self.cache.get(key)
        if cached is not None:
            try:
                return JobSearchOutcome(
                    jobs=_POSTINGS.validate_json(cached), source=self.provider.name, cached=True
                )
            except ValidationError:
                logger.warning("cache_entry_invalid", extra={"key": key})

        jobs = await self.provider.search(query)
        await self.cache.set(key, _POSTINGS.dump_json(jobs).decode(), self.ttl)
        return JobSearchOutcome(jobs=jobs, source=self.provider.name, cached=False)
