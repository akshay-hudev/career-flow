from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_current_user
from backend.models.models import Resume, User
from backend.schemas.schemas import CareerAdviceRequest, CareerAdviceResponse
from backend.services.llm_service import generate_career_advice
from backend.services.semantic_matcher import compute_match

router = APIRouter(prefix="/api/v1/match", tags=["Match"])


def _get_owned_resume(db: Session, resume_id: int, user_id: int) -> Resume:
    """Fetch a resume and verify the caller owns it. 404 on mismatch."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume or resume.user_id != user_id:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return resume


@router.post("/advice", response_model=CareerAdviceResponse)
async def get_career_advice(
    request: CareerAdviceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Career advice for the caller's resume against one job."""
    resume = _get_owned_resume(db, request.resume_id, current_user.id)
    match = compute_match(resume.raw_text, f"{request.job_title}\n{request.job_description}")

    advice = await generate_career_advice(
        resume_text=resume.raw_text,
        job_title=request.job_title,
        job_description=request.job_description,
        matched_skills=match.matched_skills,
        skill_gaps=match.missing_skills,
        ats_score=match.score,
    )

    return CareerAdviceResponse(
        ats_score=match.score,
        skill_gaps=match.missing_skills,
        matched_skills=match.matched_skills,
        improvement_suggestions=advice.get("improvement_suggestions", []),
        cover_letter_draft=advice.get("cover_letter_draft", ""),
        interview_tips=advice.get("interview_tips", []),
    )
