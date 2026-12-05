from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.models.models import JobStatus
from backend.schemas.common import LongText, ShortText

JobSource = Literal["adzuna", "demo"]


class JobPosting(BaseModel):
    """A listing as returned by a job provider (cached as-is)."""

    external_id: str
    title: str
    company: str | None = None
    location: str | None = None
    description: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    job_url: str | None = None
    posted_at: datetime | None = None


class JobResult(JobPosting):
    match_score: float | None = Field(
        default=None, description="TF-IDF cosine similarity to the resume, 0-100."
    )
    matched_skills: list[str] = []
    missing_skills: list[str] = []


class JobSearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    location: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)
    ] = "India"
    results: int = Field(default=20, ge=1, le=50)
    resume_id: int | None = Field(default=None, description="Rank results against this resume.")


class JobSearchResponse(BaseModel):
    query: str
    location: str
    total: int
    source: JobSource = Field(description="'demo' means built-in sample listings, not real jobs.")
    cached: bool
    ranked: bool
    jobs: list[JobResult]


class SaveJobRequest(BaseModel):
    resume_id: int | None = None
    job_external_id: ShortText
    title: ShortText
    company: Annotated[str, StringConstraints(max_length=255)] | None = None
    location: Annotated[str, StringConstraints(max_length=255)] | None = None
    description: LongText | None = None
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    job_url: Annotated[str, StringConstraints(max_length=1024, pattern=r"^https?://")] | None = None
    match_score: float | None = Field(default=None, ge=0, le=100)


class UpdateJobStatus(BaseModel):
    status: JobStatus
    notes: Annotated[str, StringConstraints(max_length=5000)] | None = None


class SavedJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_external_id: str
    title: str
    company: str | None
    location: str | None
    job_url: str | None
    salary_min: float | None
    salary_max: float | None
    match_score: float | None
    status: JobStatus
    notes: str | None
    saved_at: datetime | None
    applied_at: datetime | None
