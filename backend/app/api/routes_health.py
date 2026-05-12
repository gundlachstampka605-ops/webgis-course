from fastapi import APIRouter

from app.config import get_settings
from app.schemas.api_models import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(version=get_settings().app_version)
