from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from backend.schemas.common import ShortText

# --- requests / responses -------------------------------------------------


class CareerAdviceRequest(BaseModel):
    resume_id: int
    job_title: ShortText
    job_description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=20, max_length=20_000)
    ]


class DegradableResponse(BaseModel):
    degraded: bool = Field(
        default=False,
        description="True when the AI model was unavailable and a rule-based fallback was used.",
    )
    notice: str | None = Field(default=None, description="User-facing explanation when degraded.")


class CareerAdviceResponse(DegradableResponse):
    match_score: float = Field(description="TF-IDF cosine similarity to the job, 0-100.")
    matched_skills: list[str]
    missing_skills: list[str]
    improvement_suggestions: list[str]
    interview_tips: list[str]
    cover_letter_draft: str | None


QuestionType = Literal["technical", "behavioral", "situational", "hr"]
Difficulty = Literal["easy", "medium", "hard"]


class GenerateQuestionsRequest(BaseModel):
    resume_id: int
    job_title: ShortText
    job_description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000)] = (
        ""
    )
    question_type: QuestionType = "technical"
    count: int = Field(default=5, ge=1, le=10)


class EvaluateAnswerRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)
    ]
    user_answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=20, max_length=8000)
    ]
    job_title: ShortText
    ideal_answer_framework: Annotated[str, StringConstraints(max_length=4000)] = ""


# --- shapes the model must return (validated, never trusted) ----------------

Item = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=600)]


class AdviceLLMOutput(BaseModel):
    improvement_suggestions: list[Item] = Field(min_length=1, max_length=8)
    interview_tips: list[Item] = Field(min_length=1, max_length=8)
    cover_letter_draft: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=80, max_length=6000)
    ]


class SummaryLLMOutput(BaseModel):
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=800)]


class InterviewQuestion(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=600)]
    ideal_answer_framework: Item
    difficulty: Difficulty


class QuestionsLLMOutput(BaseModel):
    questions: list[InterviewQuestion] = Field(min_length=1, max_length=10)


class EvaluationLLMOutput(BaseModel):
    score: float = Field(ge=0, le=10)
    strengths: list[Item] = Field(max_length=6)
    improvements: list[Item] = Field(max_length=6)
    sample_better_answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)
    ]
    verdict: Item


class QuestionsResponse(DegradableResponse):
    questions: list[InterviewQuestion]


class EvaluationResponse(DegradableResponse):
    score: float | None = Field(description="0-10, or null when the answer could not be scored.")
    score_out_of: int = 10
    strengths: list[str]
    improvements: list[str]
    sample_better_answer: str | None
    verdict: str | None
