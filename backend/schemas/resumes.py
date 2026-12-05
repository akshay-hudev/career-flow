from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ParsedResume(BaseModel):
    skills: list[str] = []
    experience_years: float | None = None
    education: list[str] = []
    companies: list[str] = []
    summary: str | None = None


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    parsed_data: ParsedResume | None
    completeness_score: float | None = Field(
        description="0-100 heuristic for how complete the resume's sections look. "
        "Not an applicant-tracking-system score."
    )
    uploaded_at: datetime | None


class ResumeUploadOut(ResumeOut):
    degraded: bool = Field(
        default=False, description="True if the AI summary could not be generated."
    )
    notice: str | None = None
