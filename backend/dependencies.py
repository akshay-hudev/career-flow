"""FastAPI dependencies. Shared objects live on ``app.state`` (built by the
application factory), which keeps them swappable in tests."""

from __future__ import annotations

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.database import get_db
from backend.errors import UnauthorizedError
from backend.models.models import User
from backend.services.auth_service import InvalidTokenError, decode_access_token
from backend.services.job_search import JobSearchService
from backend.services.llm import LLMClient

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_llm(request: Request) -> LLMClient:
    llm: LLMClient = request.app.state.llm
    return llm


def get_job_search(request: Request) -> JobSearchService:
    service: JobSearchService = request.app.state.job_search
    return service


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not token:
        raise UnauthorizedError("Sign in to continue.")
    try:
        user_id = decode_access_token(token, settings.secret_key)
    except InvalidTokenError:
        raise UnauthorizedError() from None
    user = db.get(User, user_id)
    if user is None:  # account deleted after the token was issued
        raise UnauthorizedError()
    return user
