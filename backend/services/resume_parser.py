"""PDF resume parsing: text extraction plus keyword heuristics.

pdfplumber extracts the text layer; scanned (image-only) PDFs therefore yield
no text and are rejected by the caller. Structure is inferred with simple
keyword rules, which is fast and explainable but misses unusual layouts.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pdfplumber

from backend.services.skills import find_skills, sorted_skills

# A resume longer than this is almost certainly not a resume; it also bounds
# the CPU time one upload can consume.
MAX_PAGES = 10

EDUCATION_KEYWORDS = (
    "b.e", "b.tech", "m.tech", "bsc", "msc", "mba", "phd", "bachelor", "master",
    "engineering", "computer science", "information technology", "university",
    "college", "institute",
)  # fmt: skip

COMPANY_KEYWORDS = (
    "technologies", "tech", "systems", "solutions", "software", "consulting",
    "services", "labs", "studio", "digital", "innovations", "ventures", "pvt",
    "ltd", "inc", "corp",
)  # fmt: skip

EXPERIENCE_PATTERNS = (
    re.compile(r"(\d{1,2})\+?\s*years?\s*(?:of\s*)?experience", re.IGNORECASE),
    re.compile(r"experience\s*(?:of\s*)?(\d{1,2})\+?\s*years?", re.IGNORECASE),
)


class PDFTextError(ValueError):
    """The file could not be read as a PDF or has no extractable text."""


@dataclass
class ParsedResumeData:
    skills: list[str] = field(default_factory=list)
    experience_years: float | None = None
    education: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    summary: str | None = None


def extract_text_from_pdf(file_bytes: bytes, max_pages: int = MAX_PAGES) -> str:
    """Extract the text layer of the first ``max_pages`` pages."""
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            if len(pdf.pages) > max_pages:
                raise PDFTextError(f"PDF has more than {max_pages} pages.")
            parts = [page.extract_text() or "" for page in pdf.pages]
    except PDFTextError:
        raise
    except Exception as exc:  # pdfminer raises many unrelated exception types
        raise PDFTextError("File is not a readable PDF.") from exc
    return "\n".join(p for p in parts if p).strip()


def extract_experience_years(text: str) -> float | None:
    for pattern in EXPERIENCE_PATTERNS:
        match = pattern.search(text)
        if match:
            return float(match.group(1))
    return None


def _unique(items: list[str], limit: int) -> list[str]:
    """De-duplicate while keeping first-seen order (sets would shuffle output)."""
    seen: dict[str, None] = {}
    for item in items:
        seen.setdefault(item, None)
    return list(seen)[:limit]


def extract_education(text: str) -> list[str]:
    lines = (line.strip() for line in text.splitlines())
    matches = [
        line[:200]
        for line in lines
        if len(line) > 5 and any(kw in line.lower() for kw in EDUCATION_KEYWORDS)
    ]
    return _unique(matches, 5)


def extract_companies(text: str) -> list[str]:
    matches = []
    for raw in text.splitlines():
        line = raw.strip()
        words = set(re.findall(r"[a-z]+", line.lower()))
        if 3 < len(line) < 60 and not line.startswith("•") and words & set(COMPANY_KEYWORDS):
            matches.append(line)
    return _unique(matches, 8)


_SUMMARY_HEADING = re.compile(
    r"^\s*(?:professional summary|career objective|summary|profile|objective|about me)"
    r"\s*(?::\s*(?P<inline>\S.*))?$",
    re.IGNORECASE | re.MULTILINE,
)


def extract_summary(text: str) -> str | None:
    """Text of a "Summary"/"Profile"/"Objective" section, if the resume has one."""
    match = _SUMMARY_HEADING.search(text)
    if not match:
        return None
    lines = [match.group("inline").strip()] if match.group("inline") else []
    for raw in text[match.end() :].splitlines():
        line = raw.strip()
        if not line:
            if lines:
                break
            continue
        # A short upper-case or colon-terminated line starts the next section.
        if lines and len(line) < 40 and (line.isupper() or line.endswith(":")):
            break
        lines.append(line)
        if sum(len(x) for x in lines) >= 400:
            break
    summary = " ".join(lines)[:400].strip()
    return summary or None


def completeness_score(parsed: ParsedResumeData, raw_text: str) -> float:
    """Heuristic 0-100 score for how complete the resume's sections look.

    This is NOT an applicant-tracking-system score: it only checks that the
    parser found skills, education, experience, employers and a summary.
    Weights: skills 40 (3 per skill), education 20, experience 20 (10 if the
    word appears without a year count), companies 10, summary 10.
    """
    score = float(min(40, len(parsed.skills) * 3))
    score += 20 if parsed.education else 0
    if parsed.experience_years:
        score += 20
    elif "experience" in raw_text.lower():
        score += 10
    score += min(10, len(parsed.companies) * 2)
    score += 10 if parsed.summary else 0
    return round(min(score, 100.0), 1)


def parse_resume_text(raw_text: str) -> tuple[ParsedResumeData, float]:
    parsed = ParsedResumeData(
        skills=sorted_skills(find_skills(raw_text)),
        experience_years=extract_experience_years(raw_text),
        education=extract_education(raw_text),
        companies=extract_companies(raw_text),
        summary=extract_summary(raw_text),
    )
    return parsed, completeness_score(parsed, raw_text)


def parse_resume(file_bytes: bytes) -> tuple[str, ParsedResumeData, float]:
    """Full pipeline: (raw_text, parsed_data, completeness_score).

    Raises PDFTextError if the PDF is unreadable or contains no text layer.
    CPU-bound: call it from a worker thread, not the event loop.
    """
    raw_text = extract_text_from_pdf(file_bytes)
    if not raw_text:
        raise PDFTextError("No extractable text. Scanned (image-only) PDFs are not supported.")
    parsed, score = parse_resume_text(raw_text)
    return raw_text, parsed, score
