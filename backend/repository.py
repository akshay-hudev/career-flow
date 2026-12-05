"""Owner-scoped data access. Every lookup filters by the caller's user id and
reports "not found" for other users' rows, so IDs cannot be probed."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.errors import NotFoundError
from backend.models.models import JobStatus, Resume, SavedJob


def get_owned_resume(db: Session, resume_id: int, user_id: int) -> Resume:
    resume = db.scalars(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
    ).first()
    if resume is None:
        raise NotFoundError("Resume not found.")
    return resume


def list_resumes(db: Session, user_id: int) -> list[Resume]:
    stmt = (
        select(Resume)
        .where(Resume.user_id == user_id)
        .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
    )
    return list(db.scalars(stmt))


def get_owned_saved_job(db: Session, job_id: int, user_id: int) -> SavedJob:
    job = db.scalars(
        select(SavedJob).where(SavedJob.id == job_id, SavedJob.user_id == user_id)
    ).first()
    if job is None:
        raise NotFoundError("Saved job not found.")
    return job


def list_saved_jobs(db: Session, user_id: int, status: JobStatus | None = None) -> list[SavedJob]:
    stmt = select(SavedJob).where(SavedJob.user_id == user_id)
    if status is not None:
        stmt = stmt.where(SavedJob.status == status)
    return list(db.scalars(stmt.order_by(SavedJob.saved_at.desc(), SavedJob.id.desc())))
