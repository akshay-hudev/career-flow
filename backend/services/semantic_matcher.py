"""Resume-to-job relevance scoring with TF-IDF and cosine similarity.

Correctness rule: every vector that is compared must come from the SAME fitted
vectorizer. For each request we fit one ``TfidfVectorizer`` on the corpus
``[resume, job_1, ..., job_n]`` and compare row 0 against the other rows. The
vocabulary and IDF weights therefore describe this request's corpus only, which
is why nothing is cached or persisted between requests: a vector fitted for one
search is meaningless in another.

The vectorizer is created per call (never shared at module level), so
concurrent requests in the threadpool cannot race on fitted state.

The score is a lexical similarity, not semantic understanding: synonyms that
share no tokens ("k8s" vs "Kubernetes") do not contribute. Skill overlap is
reported separately (see ``backend.services.skills``) so users can see why a
job scored the way it did.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.services.skills import find_skills, sorted_skills

# Bound CPU per request; resumes and Adzuna snippets are well under these.
MAX_RESUME_CHARS = 12_000
MAX_JOB_CHARS = 6_000

T = TypeVar("T")


@dataclass(frozen=True)
class MatchResult:
    """Similarity of one job to the resume, plus skill overlap."""

    score: float  # cosine similarity scaled to 0-100, rounded to 2 dp
    matched_skills: list[str]
    missing_skills: list[str]


def _new_vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        stop_words="english",
        sublinear_tf=True,  # dampen repeated keywords so stuffing has less effect
        ngram_range=(1, 2),  # keep phrases such as "machine learning", "spring boot"
        lowercase=True,
    )


def similarity_scores(resume_text: str, job_texts: Sequence[str]) -> list[float]:
    """Cosine similarity (0-100) of the resume to each job text, in input order.

    All texts are vectorised together by one vectorizer fitted for this call.
    Empty job texts score 0. If the corpus has no usable terms at all (for
    example, only stop words), every score is 0.
    """
    if not job_texts:
        return []
    corpus = [resume_text[:MAX_RESUME_CHARS]] + [t[:MAX_JOB_CHARS] for t in job_texts]
    try:
        matrix = _new_vectorizer().fit_transform(corpus)
    except ValueError:  # empty vocabulary
        return [0.0] * len(job_texts)
    sims = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    return [round(float(s) * 100, 2) for s in sims]


def skill_overlap(resume_skills: set[str], job_text: str) -> tuple[list[str], list[str]]:
    """Return (matched, missing) skills for one job description."""
    job_skills = find_skills(job_text)
    return sorted_skills(resume_skills & job_skills), sorted_skills(job_skills - resume_skills)


def match_jobs(resume_text: str, job_texts: Sequence[str]) -> list[MatchResult]:
    """Score every job text against the resume (one shared TF-IDF space)."""
    scores = similarity_scores(resume_text, job_texts)
    resume_skills = find_skills(resume_text)
    results = []
    for score, text in zip(scores, job_texts, strict=True):
        matched, missing = skill_overlap(resume_skills, text)
        results.append(MatchResult(score=score, matched_skills=matched, missing_skills=missing))
    return results


def compute_match(resume_text: str, job_text: str) -> MatchResult:
    """Score a single job against the resume."""
    return match_jobs(resume_text, [job_text])[0]


def rank_jobs[T](
    resume_text: str, jobs: Sequence[T], text_of: Callable[[T], str]
) -> list[tuple[T, MatchResult]]:
    """Return ``(job, match)`` pairs sorted by descending score.

    The sort is stable, so equally scored jobs keep the provider's order.
    """
    matches = match_jobs(resume_text, [text_of(job) for job in jobs])
    pairs = list(zip(jobs, matches, strict=True))
    pairs.sort(key=lambda pair: pair[1].score, reverse=True)
    return pairs
