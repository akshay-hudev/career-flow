from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend import rate_limit, repository
from backend.database import get_db
from backend.dependencies import get_current_user, get_llm
from backend.models.models import User
from backend.schemas.guidance import CareerAdviceRequest, CareerAdviceResponse
from backend.services.guidance import career_advice
from backend.services.llm import LLMClient
from backend.services.semantic_matcher import compute_match

router = APIRouter(prefix="/api/v1/match", tags=["Guidance"])


@router.post(
    "/advice",
    response_model=CareerAdviceResponse,
    dependencies=[Depends(rate_limit.limit_by_user(rate_limit.LLM))],
)
async def get_career_advice(
    request: CareerAdviceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    llm: LLMClient = Depends(get_llm),
) -> CareerAdviceResponse:
    """Match score, skill gaps and AI advice for the caller's resume against one job.

    The score and skills are always computed locally; only the suggestions and
    cover letter come from the model. If the model fails, the response is
    marked ``degraded`` and uses rule-based suggestions.
    """
    resume = await run_in_threadpool(
        repository.get_owned_resume, db, request.resume_id, current_user.id
    )
    match = await run_in_threadpool(
        compute_match, resume.raw_text, f"{request.job_title}\n{request.job_description}"
    )
    return await career_advice(
        llm,
        resume_text=resume.raw_text,
        job_title=request.job_title,
        job_description=request.job_description,
        match=match,
    )
