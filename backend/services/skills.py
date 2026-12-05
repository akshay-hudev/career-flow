"""Keyword-based technical skill extraction.

This is a deliberately simple, explainable extractor: a curated list of skills,
each with a regular expression and a canonical display name. It is used both to
describe an uploaded resume and to compute matched/missing skills for a job.

Short or ambiguous names (C, Go, R, REST) are matched case-sensitively so that
ordinary English ("go to market", "the rest of the team") is not reported as a
skill. The list is not exhaustive; unknown skills are simply not detected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    name: str
    pattern: re.Pattern[str]


def _ci(expr: str) -> re.Pattern[str]:
    return re.compile(expr, re.IGNORECASE)


def _cs(expr: str) -> re.Pattern[str]:
    return re.compile(expr)


# Boundaries that also work for names containing symbols (c++, node.js, ci/cd).
_B = r"(?<![\w.+#-])"
_E = r"(?![\w+#])"

SKILLS: tuple[Skill, ...] = (
    # Languages
    Skill("Python", _ci(rf"{_B}python{_E}")),
    Skill("Java", _ci(rf"{_B}java{_E}(?!\s*script)")),
    Skill("JavaScript", _ci(rf"{_B}(?:javascript|ecmascript|es6){_E}")),
    Skill("TypeScript", _ci(rf"{_B}typescript{_E}")),
    Skill("C++", _ci(rf"{_B}c\+\+(?![\w+])")),
    Skill("C#", _ci(rf"{_B}c#(?!\w)")),
    Skill("C", _cs(rf"{_B}C(?![\w+#-])")),
    Skill("Go", _cs(rf"{_B}(?:Go(?:lang)?|golang)(?![\w+#-])")),
    Skill("Rust", _ci(rf"{_B}rust{_E}")),
    Skill("Kotlin", _ci(rf"{_B}kotlin{_E}")),
    Skill("Scala", _ci(rf"{_B}scala{_E}")),
    Skill("R", _cs(rf"{_B}R{_E}(?=\s*(?:,|/|\)|programming|language|studio))")),
    Skill("SQL", _ci(rf"{_B}sql{_E}")),
    Skill("Bash", _ci(rf"{_B}(?:bash|shell scripting){_E}")),
    # Web / frameworks
    Skill("React", _cs(rf"{_B}(?:React(?:\.js|JS|js)?|react\.?js){_E}(?!\s*Native)")),
    Skill("React Native", _ci(rf"{_B}react\s+native{_E}")),
    Skill("Next.js", _ci(rf"{_B}next\.?js{_E}")),
    Skill("Vue", _ci(rf"{_B}vue(?:\.js)?{_E}")),
    Skill("Angular", _ci(rf"{_B}angular(?:js)?{_E}")),
    Skill("Node.js", _ci(rf"{_B}node(?:\.js|js){_E}")),
    Skill("Express", _ci(rf"{_B}express(?:\.js|js){_E}")),
    Skill("Django", _ci(rf"{_B}django{_E}")),
    Skill("Flask", _ci(rf"{_B}flask{_E}")),
    Skill("FastAPI", _ci(rf"{_B}fastapi{_E}")),
    Skill("Spring Boot", _ci(rf"{_B}spring\s*boot{_E}")),
    Skill("Spring", _cs(rf"{_B}Spring{_E}(?!\s*[Bb]oot)(?!\s*\d)")),
    Skill(".NET", _ci(r"(?<![\w])\.net(?:\s*core)?(?!\w)|asp\.net")),
    Skill("HTML", _ci(rf"{_B}html5?{_E}")),
    Skill("CSS", _ci(rf"{_B}css3?{_E}")),
    Skill("Tailwind CSS", _ci(rf"{_B}tailwind(?:\s*css)?{_E}")),
    Skill("REST APIs", _cs(rf"{_B}(?:REST(?:ful)?|[Rr]estful)(?:\s+APIs?)?{_E}")),
    Skill("GraphQL", _ci(rf"{_B}graphql{_E}")),
    Skill("gRPC", _ci(rf"{_B}grpc{_E}")),
    # Data stores / messaging
    Skill("PostgreSQL", _ci(rf"{_B}(?:postgres(?:ql)?){_E}")),
    Skill("MySQL", _ci(rf"{_B}mysql{_E}")),
    Skill("MongoDB", _ci(rf"{_B}mongo(?:db)?{_E}")),
    Skill("Redis", _ci(rf"{_B}redis{_E}")),
    Skill("Elasticsearch", _ci(rf"{_B}elastic\s*search{_E}")),
    Skill("Kafka", _ci(rf"{_B}kafka{_E}")),
    Skill("RabbitMQ", _ci(rf"{_B}rabbitmq{_E}")),
    # Cloud / infra
    Skill("AWS", _ci(rf"{_B}(?:aws|amazon web services){_E}")),
    Skill("GCP", _ci(rf"{_B}(?:gcp|google cloud){_E}")),
    Skill("Azure", _ci(rf"{_B}azure{_E}")),
    Skill("Docker", _ci(rf"{_B}docker{_E}")),
    Skill("Kubernetes", _ci(rf"{_B}(?:kubernetes|k8s){_E}")),
    Skill("Terraform", _ci(rf"{_B}terraform{_E}")),
    Skill("CI/CD", _ci(rf"{_B}ci\s*/\s*cd{_E}")),
    Skill("Linux", _ci(rf"{_B}linux{_E}")),
    Skill("Git", _ci(rf"{_B}git{_E}")),
    Skill("Microservices", _ci(rf"{_B}micro-?services?{_E}")),
    # Data / ML
    Skill("Pandas", _ci(rf"{_B}pandas{_E}")),
    Skill("NumPy", _ci(rf"{_B}numpy{_E}")),
    Skill("scikit-learn", _ci(rf"{_B}(?:scikit-learn|sklearn){_E}")),
    Skill("TensorFlow", _ci(rf"{_B}tensorflow{_E}")),
    Skill("PyTorch", _ci(rf"{_B}pytorch{_E}")),
    Skill("Spark", _cs(rf"{_B}(?:Apache\s+)?Spark{_E}")),
    Skill("Airflow", _ci(rf"{_B}airflow{_E}")),
    Skill("Machine Learning", _ci(rf"{_B}machine learning{_E}")),
    Skill("Deep Learning", _ci(rf"{_B}deep learning{_E}")),
    Skill("NLP", _ci(rf"{_B}(?:nlp|natural language processing){_E}")),
    Skill("Computer Vision", _ci(rf"{_B}computer vision{_E}")),
    Skill("OpenCV", _ci(rf"{_B}opencv{_E}")),
    Skill("LangChain", _ci(rf"{_B}langchain{_E}")),
)


def find_skills(text: str) -> set[str]:
    """Return the canonical names of all known skills mentioned in ``text``."""
    if not text:
        return set()
    return {skill.name for skill in SKILLS if skill.pattern.search(text)}


def sorted_skills(skills: set[str]) -> list[str]:
    """Stable, case-insensitive ordering for API output."""
    return sorted(skills, key=str.lower)
