import pytest

from backend.services.resume_parser import (
    ParsedResumeData,
    PDFTextError,
    completeness_score,
    extract_education,
    extract_experience_years,
    extract_summary,
    extract_text_from_pdf,
    parse_resume_text,
)
from backend.services.skills import find_skills

SAMPLE = """Jane Doe
SUMMARY
Backend developer with 4+ years of experience building Python and FastAPI services
on PostgreSQL, Docker and AWS, with a focus on reliability and observability.

B.Tech in Computer Science, Example Institute of Technology
Acme Technologies Pvt Ltd - Software Engineer
"""


class TestSkills:
    def test_extracts_known_skills_with_canonical_names(self) -> None:
        assert {"Python", "FastAPI", "PostgreSQL", "Docker", "AWS"} <= find_skills(SAMPLE)

    def test_ambiguous_short_words_are_not_skills(self) -> None:
        text = "We go to market fast; the rest of the team will react. Spring 2024 cohort."
        assert find_skills(text) == set()

    def test_symbol_skills(self) -> None:
        assert {"C", "C++", "C#", "Node.js", "CI/CD", "HTML", "CSS"} <= find_skills(
            "C/C++, C#, node.js, CI/CD, HTML/CSS"
        )

    def test_java_is_not_javascript(self) -> None:
        assert find_skills("JavaScript only") == {"JavaScript"}


class TestExperience:
    @pytest.mark.parametrize(
        ("text", "years"),
        [
            ("5 years of experience", 5.0),
            ("3+ years experience in Python", 3.0),
            ("Experience of 7 years", 7.0),
            ("Fresh graduate", None),
        ],
    )
    def test_years(self, text: str, years: float | None) -> None:
        assert extract_experience_years(text) == years


class TestEducation:
    def test_finds_degree_lines_in_order(self) -> None:
        edu = extract_education(SAMPLE)
        assert edu[0].startswith("B.Tech in Computer Science")

    def test_empty_text(self) -> None:
        assert extract_education("") == []


class TestCompleteness:
    def test_complete_resume_scores_high(self) -> None:
        parsed, score = parse_resume_text(SAMPLE)
        assert parsed.experience_years == 4.0
        assert parsed.summary is not None
        assert score >= 60

    def test_empty_resume_scores_zero(self) -> None:
        assert completeness_score(ParsedResumeData(), "") == 0.0

    def test_capped_at_100(self) -> None:
        parsed = ParsedResumeData(
            skills=[f"s{i}" for i in range(50)],
            experience_years=10,
            education=["B.Tech"],
            companies=["A", "B", "C", "D", "E", "F"],
            summary="x",
        )
        assert completeness_score(parsed, "") == 100.0


class TestPdfExtraction:
    def test_non_pdf_bytes_raise_pdf_text_error(self) -> None:
        with pytest.raises(PDFTextError):
            extract_text_from_pdf(b"not a pdf at all")


class TestSummary:
    def test_reads_summary_section(self) -> None:
        text = "Jane\nPROFILE\nBuilds APIs in Python.\nLoves tests.\nSKILLS\nPython"
        assert extract_summary(text) == "Builds APIs in Python. Loves tests."

    def test_inline_heading(self) -> None:
        assert extract_summary("Objective: Backend role in fintech") == "Backend role in fintech"

    def test_no_section(self) -> None:
        assert extract_summary("Jane Doe\nPython developer") is None
