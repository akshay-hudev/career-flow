from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend import rate_limit, repository
from backend.database import get_db
from backend.dependencies import get_current_user, get_llm
from backend.models.models import User
from backend.schemas.guidance import (
    EvaluateAnswerRequest,
    EvaluationResponse,
    GenerateQuestionsRequest,
    QuestionsResponse,
)
from backend.services import guidance
from backend.services.llm import LLMClient

router = APIRouter(
    prefix="/api/v1/interview",
    tags=["Interview"],
    dependencies=[Depends(rate_limit.limit_by_user(rate_limit.LLM))],
)


@router.post("/questions", response_model=QuestionsResponse)
async def get_questions(
    request: GenerateQuestionsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    llm: LLMClient = Depends(get_llm),
) -> QuestionsResponse:
    """Practice questions for a role, tailored with the caller's resume skills."""
    resume = await run_in_threadpool(
        repository.get_owned_resume, db, request.resume_id, current_user.id
    )
    skills = list((resume.parsed_data or {}).get("skills") or [])
    return await guidance.interview_questions(
        llm,
        job_title=request.job_title,
        job_description=request.job_description,
        skills=skills,
        question_type=request.question_type,
        count=request.count,
    )


@router.post("/evaluate", response_model=EvaluationResponse)
async def evaluate(
    request: EvaluateAnswerRequest,
    current_user: User = Depends(get_current_user),
    llm: LLMClient = Depends(get_llm),
) -> EvaluationResponse:
    """Score a practice answer (0-10) with strengths and improvements."""
    return await guidance.evaluate_answer(
        llm,
        question=request.question,
        answer=request.user_answer,
        job_title=request.job_title,
        ideal_framework=request.ideal_answer_framework,
    )
