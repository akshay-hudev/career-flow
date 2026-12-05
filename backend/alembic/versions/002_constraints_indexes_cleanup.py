"""constraints, indexes and dead-schema cleanup

- saved_jobs: UNIQUE(user_id, job_external_id) replaces check-then-insert
  de-duplication, which raced under concurrent saves. Existing duplicates are
  removed first (the earliest row is kept).
- Indexes that serve the real queries: (user_id, uploaded_at) on resumes and
  (user_id, saved_at) on saved_jobs. Both lead with user_id, so they also
  cover the foreign keys. saved_jobs.resume_id gets an index so deleting a
  resume does not scan saved_jobs.
- Foreign keys gain ON DELETE behaviour: deleting a user removes their data;
  deleting a resume keeps saved jobs and clears their resume_id (previously
  the delete failed with a foreign-key violation).
- Drops resumes.embedding_json: those per-document TF-IDF vectors had
  document-specific vocabularies and could not be compared.
- Clears saved_jobs.match_score values written by the old ranking code for
  the same reason; new saves store scores from the corrected matcher.
- Renames resumes.ats_score to completeness_score: it is a section-
  completeness heuristic, not an applicant-tracking-system score.
- Drops job_searches, which nothing ever wrote to.
- Drops indexes duplicated by primary keys or by the new unique constraint.

Revision ID: 002_constraints_indexes_cleanup
Revises: 001_initial
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "002_constraints_indexes_cleanup"
down_revision: str | None = "001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _drop_foreign_key(table: str, column: str) -> None:
    inspector = sa.inspect(op.get_bind())
    for fk in inspector.get_foreign_keys(table):
        if fk["constrained_columns"] == [column] and fk["name"]:
            op.drop_constraint(fk["name"], table, type_="foreignkey")


def upgrade() -> None:
    # --- users: normalise e-mail case where it cannot collide -----------------
    op.execute(
        """
        UPDATE users SET email = lower(email)
        WHERE email <> lower(email)
          AND NOT EXISTS (SELECT 1 FROM users u2 WHERE u2.email = lower(users.email))
        """
    )

    # --- saved_jobs: data fixes before tightening constraints -----------------
    op.execute(
        "UPDATE saved_jobs SET job_external_id = 'legacy-' || id WHERE job_external_id IS NULL"
    )
    op.execute(
        """
        DELETE FROM saved_jobs a
        USING saved_jobs b
        WHERE a.user_id = b.user_id
          AND a.job_external_id = b.job_external_id
          AND a.id > b.id
        """
    )
    op.execute("UPDATE saved_jobs SET status = 'saved' WHERE status IS NULL")
    op.execute("UPDATE saved_jobs SET match_score = NULL")

    op.alter_column("saved_jobs", "job_external_id", existing_type=sa.String(255), nullable=False)
    op.alter_column(
        "saved_jobs",
        "status",
        existing_type=sa.Enum(name="jobstatus"),
        nullable=False,
        server_default="saved",
    )
    op.alter_column("saved_jobs", "job_url", existing_type=sa.String(512), type_=sa.String(1024))
    op.create_unique_constraint(
        "uq_saved_jobs_user_id_job_external_id", "saved_jobs", ["user_id", "job_external_id"]
    )
    op.create_check_constraint(
        "ck_saved_jobs_match_score_range", "saved_jobs", "match_score >= 0 AND match_score <= 100"
    )

    # --- indexes ---------------------------------------------------------------
    op.create_index("ix_saved_jobs_user_id_saved_at", "saved_jobs", ["user_id", "saved_at"])
    op.create_index("ix_saved_jobs_resume_id", "saved_jobs", ["resume_id"])
    op.create_index("ix_resumes_user_id_uploaded_at", "resumes", ["user_id", "uploaded_at"])
    op.drop_index("ix_saved_jobs_job_external_id", table_name="saved_jobs")
    op.drop_index("ix_saved_jobs_id", table_name="saved_jobs")
    op.drop_index("ix_resumes_id", table_name="resumes")
    op.drop_index("ix_users_id", table_name="users")

    # --- foreign keys with ON DELETE behaviour --------------------------------
    # 001 created unnamed constraints, so look the names up rather than
    # assuming PostgreSQL's defaults.
    _drop_foreign_key("resumes", "user_id")
    op.create_foreign_key(
        "fk_resumes_user_id_users", "resumes", "users", ["user_id"], ["id"], ondelete="CASCADE"
    )
    _drop_foreign_key("saved_jobs", "user_id")
    op.create_foreign_key(
        "fk_saved_jobs_user_id_users",
        "saved_jobs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    _drop_foreign_key("saved_jobs", "resume_id")
    op.create_foreign_key(
        "fk_saved_jobs_resume_id_resumes",
        "saved_jobs",
        "resumes",
        ["resume_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # --- resumes ---------------------------------------------------------------
    op.drop_column("resumes", "embedding_json")
    op.alter_column("resumes", "ats_score", new_column_name="completeness_score")
    op.create_check_constraint(
        "ck_resumes_completeness_score_range",
        "resumes",
        "completeness_score >= 0 AND completeness_score <= 100",
    )

    # --- dead table --------------------------------------------------------------
    op.drop_table("job_searches")


def downgrade() -> None:
    op.create_table(
        "job_searches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("query", sa.String(255), nullable=False),
        sa.Column("location", sa.String(255), nullable=True),
        sa.Column("results_count", sa.Integer(), nullable=True),
        sa.Column(
            "searched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="job_searches_user_id_fkey"),
        sa.PrimaryKeyConstraint("id", name="job_searches_pkey"),
    )
    op.create_index("ix_job_searches_id", "job_searches", ["id"])

    op.drop_constraint("ck_resumes_completeness_score_range", "resumes", type_="check")
    op.alter_column("resumes", "completeness_score", new_column_name="ats_score")
    op.add_column("resumes", sa.Column("embedding_json", sa.JSON(), nullable=True))

    op.drop_constraint("fk_saved_jobs_resume_id_resumes", "saved_jobs", type_="foreignkey")
    op.create_foreign_key(
        "saved_jobs_resume_id_fkey", "saved_jobs", "resumes", ["resume_id"], ["id"]
    )
    op.drop_constraint("fk_saved_jobs_user_id_users", "saved_jobs", type_="foreignkey")
    op.create_foreign_key("saved_jobs_user_id_fkey", "saved_jobs", "users", ["user_id"], ["id"])
    op.drop_constraint("fk_resumes_user_id_users", "resumes", type_="foreignkey")
    op.create_foreign_key("resumes_user_id_fkey", "resumes", "users", ["user_id"], ["id"])

    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_resumes_id", "resumes", ["id"])
    op.create_index("ix_saved_jobs_id", "saved_jobs", ["id"])
    op.create_index("ix_saved_jobs_job_external_id", "saved_jobs", ["job_external_id"])
    op.drop_index("ix_resumes_user_id_uploaded_at", table_name="resumes")
    op.drop_index("ix_saved_jobs_resume_id", table_name="saved_jobs")
    op.drop_index("ix_saved_jobs_user_id_saved_at", table_name="saved_jobs")

    op.drop_constraint("ck_saved_jobs_match_score_range", "saved_jobs", type_="check")
    op.drop_constraint("uq_saved_jobs_user_id_job_external_id", "saved_jobs", type_="unique")
    op.alter_column(
        "saved_jobs",
        "job_url",
        existing_type=sa.String(1024),
        type_=sa.String(512),
        postgresql_using="left(job_url, 512)",
    )
    op.alter_column(
        "saved_jobs",
        "status",
        existing_type=sa.Enum(name="jobstatus"),
        nullable=True,
        server_default=None,
    )
    op.alter_column("saved_jobs", "job_external_id", existing_type=sa.String(255), nullable=True)
