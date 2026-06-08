from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials

from app.schemas.api_models import AuthChallengeResponse, AuthRequest, AuthResponse, UserResponse
from app.services.auth_service import (
    admin_challenge,
    bearer_scheme,
    current_user_optional,
    login_user,
    logout_token,
    register_user,
    require_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/challenge", response_model=AuthChallengeResponse)
async def challenge() -> AuthChallengeResponse:
    return AuthChallengeResponse(**admin_challenge())


@router.post("/register", response_model=AuthResponse)
async def register(payload: AuthRequest) -> AuthResponse:
    user = register_user(
        payload.name or payload.phone,
        payload.phone,
        payload.password,
        payload.role,
        payload.challenge_answer,
    )
    login = login_user(payload.phone, payload.password, payload.role, payload.challenge_answer)
    return AuthResponse(**login)


@router.post("/login", response_model=AuthResponse)
async def login(payload: AuthRequest) -> AuthResponse:
    login_data = login_user(payload.phone, payload.password, payload.role, payload.challenge_answer)
    return AuthResponse(**login_data)


@router.get("/me", response_model=UserResponse)
async def me(user: dict = Depends(require_user)) -> UserResponse:
    return UserResponse(**user)


@router.post("/logout")
async def logout(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict:
    logout_token(credentials.credentials if credentials else None)
    return {"ok": True}
