from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class JobStatus(enum.StrEnum):
    saved = "saved"
    applied = "applied"
    interviewing = "interviewing"
    rejected = "rejected"
    offered = "offered"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    # Nullable only for legacy rows created by a removed password-less endpoint;
    # such accounts cannot sign in.
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )

    resumes: Mapped[list[Resume]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    saved_jobs: Mapped[list[SavedJob]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (
        # Serves "list my resumes, newest first" and the user_id foreign key.
        Index("ix_resumes_user_id_uploaded_at", "user_id", "uploaded_at"),
        CheckConstraint(
            "completeness_score >= 0 AND completeness_score <= 100", name="completeness_score_range"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    raw_text: Mapped[str] = mapped_column(Text)
    parsed_data: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    completeness_score: Mapped[float | None] = mapped_column(Float)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="resumes")


class SavedJob(Base):
    __tablename__ = "saved_jobs"
    __table_args__ = (
        # Makes duplicate saves impossible even under concurrent requests.
        UniqueConstraint("user_id", "job_external_id"),
        # Serves "my board, newest first"; also covers the user_id foreign key.
        Index("ix_saved_jobs_user_id_saved_at", "user_id", "saved_at"),
        Index("ix_saved_jobs_resume_id", "resume_id"),
        CheckConstraint("match_score >= 0 AND match_score <= 100", name="match_score_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    resume_id: Mapped[int | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"))

    # Job data is denormalised: listings disappear from the provider over time.
    job_external_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    company: Mapped[str | None] = mapped_column(String(255))
    location: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    job_url: Mapped[str | None] = mapped_column(String(1024))

    match_score: Mapped[float | None] = mapped_column(Float)  # TF-IDF cosine, 0-100
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, name="jobstatus"), server_default=JobStatus.saved.value
    )
    notes: Mapped[str | None] = mapped_column(Text)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="saved_jobs")
