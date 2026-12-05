"""Ranking-quality tests for the TF-IDF matcher.

These assert *ordering* on hand-built resumes and job descriptions. The
previous implementation fitted a separate vectorizer per document and padded
the vectors to equal length, which produced arbitrary scores; these tests fail
against that implementation: it gave the unrelated accountant job 71.8/100
and scored the Java job almost as high as the Python job.
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.services.semantic_matcher import (
    compute_match,
    match_jobs,
    rank_jobs,
    similarity_scores,
)

PYTHON_RESUME = """
Backend engineer. Python developer with 3 years of experience building REST APIs
with FastAPI and Django. Python data pipelines with Pandas and PostgreSQL.
Wrote async Python services, pytest test suites and Docker deployments.
"""

PYTHON_JOB = """
Senior Python Developer. Build backend services in Python using FastAPI or Django.
Strong PostgreSQL, pytest and Docker skills. Experience with async Python is a plus.
"""

JAVA_JOB = """
Java Developer. Build enterprise applications with Java, Spring Boot and Hibernate.
Experience with Maven, JVM tuning and Oracle databases required.
"""

FRONTEND_JOB = """
Frontend Engineer. Build user interfaces with React, TypeScript and CSS.
Experience with Redux, Storybook and accessibility testing.
"""

ACCOUNTANT_JOB = """
Chartered Accountant. Prepare GST filings, audit financial statements and manage
statutory compliance for clients. Tally and Excel proficiency expected.
"""


def _text(job: dict[str, str]) -> str:
    return job["description"]


def test_python_resume_ranks_python_job_above_java_job() -> None:
    jobs = [
        {"id": "java", "description": JAVA_JOB},
        {"id": "python", "description": PYTHON_JOB},
    ]
    ranked = rank_jobs(PYTHON_RESUME, jobs, _text)
    assert [job["id"] for job, _ in ranked] == ["python", "java"]
    # Require a clear margin, not a coin flip. The old per-document vectors
    # happened to order these two correctly too, but with near-equal scores
    # (75.4 vs 67.7); a shared vocabulary separates them decisively.
    python_score, java_score = ranked[0][1].score, ranked[1][1].score
    assert python_score > 5 * java_score


def test_python_job_ranks_first_among_unrelated_jobs() -> None:
    jobs = [
        {"id": "accountant", "description": ACCOUNTANT_JOB},
        {"id": "frontend", "description": FRONTEND_JOB},
        {"id": "java", "description": JAVA_JOB},
        {"id": "python", "description": PYTHON_JOB},
    ]
    ranked = rank_jobs(PYTHON_RESUME, jobs, _text)
    assert ranked[0][0]["id"] == "python"
    # A job sharing no vocabulary with the resume scores exactly zero.
    accountant = next(match for job, match in ranked if job["id"] == "accountant")
    assert accountant.score == 0.0


def test_old_per_document_vectors_were_not_comparable() -> None:
    """Documents the bug that was fixed: per-document vocabularies.

    Two texts with no words in common get a positive "similarity" when each is
    vectorised by its own fit and zero-padded, because index i means a
    different word in each vector. The shared-vocabulary score is 0.
    """
    a, b = "alpha beta gamma", "delta epsilon zeta"

    def own_fit(text: str) -> np.ndarray:
        return np.asarray(TfidfVectorizer().fit_transform([text]).toarray()[0])

    va, vb = own_fit(a), own_fit(b)
    broken = float(va @ vb / (np.linalg.norm(va) * np.linalg.norm(vb)))
    assert broken > 0.9  # unrelated texts looked near-identical

    assert similarity_scores(a, [b]) == [0.0]


def test_identical_text_scores_100() -> None:
    assert similarity_scores(PYTHON_JOB, [PYTHON_JOB]) == [100.0]


def test_scores_are_bounded_and_in_input_order() -> None:
    scores = similarity_scores(PYTHON_RESUME, [JAVA_JOB, PYTHON_JOB, FRONTEND_JOB])
    assert len(scores) == 3
    assert all(0.0 <= s <= 100.0 for s in scores)
    assert scores[1] == max(scores)


def test_empty_inputs_do_not_raise() -> None:
    assert similarity_scores(PYTHON_RESUME, []) == []
    assert similarity_scores(PYTHON_RESUME, [""]) == [0.0]
    # Only stop words: the vectorizer has an empty vocabulary.
    assert similarity_scores("the and of", ["is was the"]) == [0.0]


def test_rank_is_stable_for_equal_scores() -> None:
    jobs = [{"id": str(i), "description": ""} for i in range(5)]
    ranked = rank_jobs(PYTHON_RESUME, jobs, _text)
    assert [job["id"] for job, _ in ranked] == ["0", "1", "2", "3", "4"]


def test_compute_match_reports_skill_overlap() -> None:
    match = compute_match(PYTHON_RESUME, PYTHON_JOB + " Kubernetes experience required.")
    assert {"Python", "FastAPI", "Django", "PostgreSQL", "Docker"} <= set(match.matched_skills)
    assert match.missing_skills == ["Kubernetes"]


def test_scores_depend_only_on_the_request_corpus() -> None:
    """No state leaks between calls: interleaved requests give the same answer."""
    expected = match_jobs(PYTHON_RESUME, [PYTHON_JOB, JAVA_JOB])
    match_jobs("completely different corpus about gardening", ["roses and tulips"])
    assert match_jobs(PYTHON_RESUME, [PYTHON_JOB, JAVA_JOB]) == expected


@pytest.mark.parametrize("workers", [8])
def test_concurrent_requests_are_isolated(workers: int) -> None:
    corpora = [
        (PYTHON_RESUME, [PYTHON_JOB, JAVA_JOB]),
        (FRONTEND_JOB, [FRONTEND_JOB, ACCOUNTANT_JOB]),
    ] * 20
    expected = [similarity_scores(r, jobs) for r, jobs in corpora]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        actual = list(pool.map(lambda args: similarity_scores(*args), corpora))
    assert actual == expected
