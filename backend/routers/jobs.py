from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend import rate_limit, repository
from backend.database import get_db
from backend.dependencies import get_current_user, get_job_search
from backend.errors import ConflictError, UpstreamUnavailableError
from backend.models.models import JobStatus, SavedJob, User
from backend.schemas.jobs import (
    JobPosting,
    JobResult,
    JobSearchRequest,
    JobSearchResponse,
    SavedJobOut,
    SaveJobRequest,
    UpdateJobStatus,
)
from backend.services.job_search import JobProviderError, JobQuery, JobSearchService
from backend.services.semantic_matcher import rank_jobs

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


def _job_text(job: JobPosting) -> str:
    return f"{job.title}\n{job.description or ''}"


@router.post(
    "/search",
    response_model=JobSearchResponse,
    dependencies=[Depends(rate_limit.limit_by_user(rate_limit.JOB_SEARCH))],
)
async def search(
    request: JobSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: JobSearchService = Depends(get_job_search),
) -> JobSearchResponse:
    """Search listings; with ``resume_id``, rank them by similarity to that resume."""
    resume_text: str | None = None
    if request.resume_id is not None:
        resume = await run_in_threadpool(
            repository.get_owned_resume, db, request.resume_id, current_user.id
        )
        resume_text = resume.raw_text

    try:
        outcome = await service.search(
            JobQuery(query=request.query, location=request.location, results=request.results)
        )
    except JobProviderError:
        raise UpstreamUnavailableError(
            "The job listings provider is unavailable right now. Please try again shortly.",
            code="job_provider_unavailable",
        ) from None

    if resume_text is not None and outcome.jobs:
        ranked = await run_in_threadpool(rank_jobs, resume_text, outcome.jobs, _job_text)
        results = [
            JobResult(
                **job.model_dump(),
                match_score=match.score,
                matched_skills=match.matched_skills,
                missing_skills=match.missing_skills,
            )
            for job, match in ranked
        ]
    else:
        results = [JobResult(**job.model_dump()) for job in outcome.jobs]

    return JobSearchResponse(
        query=request.query,
        location=request.location,
        total=len(results),
        source=outcome.source,
        cached=outcome.cached,
        ranked=resume_text is not None,
        jobs=results,
    )


@router.post("/save", response_model=SavedJobOut, status_code=status.HTTP_201_CREATED)
def save_job(
    request: SaveJobRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavedJob:
    """Save a job to the caller's tracker. Saving the same job twice returns 409."""
    if request.resume_id is not None:
        repository.get_owned_resume(db, request.resume_id, current_user.id)
    job = SavedJob(user_id=current_user.id, **request.model_dump())
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        # UNIQUE(user_id, job_external_id): race-free duplicate detection.
        db.rollback()
        raise ConflictError("This job is already on your board.", code="already_saved") from None
    return job


@router.get("/saved", response_model=list[SavedJobOut])
def get_my_saved_jobs(
    status: JobStatus | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SavedJob]:
    return repository.list_saved_jobs(db, current_user.id, status)


@router.patch("/saved/{job_id}/status", response_model=SavedJobOut)
def update_status(
    job_id: int,
    update: UpdateJobStatus,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavedJob:
    job = repository.get_owned_saved_job(db, job_id, current_user.id)
    job.status = update.status
    if update.notes is not None:
        job.notes = update.notes
    if update.status == JobStatus.applied and job.applied_at is None:
        job.applied_at = datetime.now(UTC)
    db.commit()
    return job


@router.delete("/saved/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_job(
    job_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> None:
    job = repository.get_owned_saved_job(db, job_id, current_user.id)
    db.delete(job)
    db.commit()
