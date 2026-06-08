from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.db.repository import list_datasets
from app.schemas.api_models import DatasetListResponse, UploadResponse
from app.services.auth_service import require_user
from app.services.geojson_loader import store_uploaded_trajectory

router = APIRouter(prefix="/upload", tags=["upload"])


@router.post("/geojson", response_model=UploadResponse)
async def upload_geojson(file: UploadFile = File(...), user: dict = Depends(require_user)) -> UploadResponse:
    if not file.filename.lower().endswith((".geojson", ".json", ".gpx")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="only .geojson, .json, or .gpx files are accepted",
        )
    content = await file.read()
    try:
        result = store_uploaded_trajectory(file.filename, content, owner_user_id=user["user_id"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UploadResponse(**result)


@router.get("/datasets", response_model=DatasetListResponse)
async def datasets(user: dict = Depends(require_user)) -> DatasetListResponse:
    return DatasetListResponse(datasets=list_datasets(user=user))
