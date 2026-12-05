import re
from dataclasses import asdict
from pathlib import PurePath

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend import rate_limit, repository
from backend.config import Settings
from backend.database import get_db
from backend.dependencies import get_current_user, get_llm, get_settings
from backend.errors import PayloadTooLargeError, UnprocessableError, UnsupportedMediaTypeError
from backend.models.models import Resume, User
from backend.schemas.resumes import ResumeOut, ResumeUploadOut
from backend.services.guidance import summarize_resume
from backend.services.llm import LLMClient
from backend.services.resume_parser import PDFTextError, parse_resume

router = APIRouter(prefix="/api/v1/resume", tags=["Resume"])

_PDF_MAGIC = b"%PDF-"
_CHUNK = 64 * 1024
_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w.\- ()]+")


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read at most ``max_bytes`` from the upload, failing as soon as it is exceeded."""
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_CHUNK):
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError(f"File is larger than {max_bytes // (1024 * 1024)} MB.")
        chunks.append(chunk)
    return b"".join(chunks)


def safe_filename(name: str | None) -> str:
    base = PurePath((name or "resume.pdf").replace("\\", "/")).name
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", base).strip() or "resume.pdf"
    return cleaned[-255:]


@router.post(
    "/upload",
    response_model=ResumeUploadOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit.limit_by_user(rate_limit.UPLOAD))],
)
async def upload_resume(
    file: UploadFile = File(..., description="PDF resume, max 5 MB"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    llm: LLMClient = Depends(get_llm),
) -> ResumeUploadOut:
    """Upload a PDF resume: extract text, skills and a completeness score."""
    data = await read_limited(file, settings.MAX_UPLOAD_BYTES)
    # Trust the bytes, not the filename or the client's Content-Type.
    if not data.startswith(_PDF_MAGIC):
        raise UnsupportedMediaTypeError("Only PDF files are supported.")

    try:
        raw_text, parsed, score = await run_in_threadpool(parse_resume, data)
    except PDFTextError as exc:
        raise UnprocessableError(str(exc), code="unreadable_pdf") from None

    # Prefer a model-written summary; keep the resume's own summary section
    # (if any) when the model is unavailable.
    result = await summarize_resume(llm, raw_text)
    degraded = result.degraded
    if result.summary:
        parsed.summary = result.summary

    resume = Resume(
        user_id=current_user.id,
        filename=safe_filename(file.filename),
        raw_text=raw_text,
        parsed_data=asdict(parsed),
        completeness_score=score,
    )

    def _save() -> Resume:
        db.add(resume)
        db.commit()
        return resume

    saved = await run_in_threadpool(_save)
    out = ResumeUploadOut.model_validate(saved)
    out.degraded = degraded
    if degraded:
        out.notice = "Your resume was parsed, but the AI summary is unavailable right now."
    return out


@router.get("/list", response_model=list[ResumeOut])
def list_my_resumes(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> list[Resume]:
    return repository.list_resumes(db, current_user.id)


@router.get("/{resume_id}", response_model=ResumeOut)
def get_resume(
    resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> Resume:
    return repository.get_owned_resume(db, resume_id, current_user.id)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> None:
    """Delete a resume. Saved jobs that referenced it are kept (resume_id is cleared)."""
    resume = repository.get_owned_resume(db, resume_id, current_user.id)
    db.delete(resume)
    db.commit()
