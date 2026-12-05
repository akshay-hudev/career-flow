from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import rate_limit
from backend.config import Settings
from backend.database import get_db
from backend.dependencies import get_current_user, get_settings
from backend.errors import ConflictError, UnauthorizedError
from backend.models.models import User
from backend.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from backend.services.auth_service import authenticate, create_access_token, hash_password

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


def _token_response(user: User, settings: Settings) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(
            user.id, settings.secret_key, settings.ACCESS_TOKEN_TTL_MINUTES
        ),
        expires_in=settings.ACCESS_TOKEN_TTL_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit.limit_by_ip(rate_limit.REGISTER))],
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = User(
        email=data.email,
        name=data.name,
        hashed_password=hash_password(data.password, settings.BCRYPT_ROUNDS),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # unique e-mail; also covers concurrent sign-ups
        db.rollback()
        raise ConflictError("An account with this e-mail already exists.") from None
    return _token_response(user, settings)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit.limit_by_ip(rate_limit.LOGIN))],
)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = authenticate(db, data.email, data.password, settings.BCRYPT_ROUNDS)
    if user is None:
        raise UnauthorizedError("Incorrect e-mail or password.")
    return _token_response(user, settings)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
