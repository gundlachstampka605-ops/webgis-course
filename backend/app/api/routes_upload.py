from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.db.repository import list_datasets
from app.schemas.api_models import DatasetListResponse, UploadResponse
from app.services.geojson_loader import store_uploaded_geojson

router = APIRouter(prefix="/upload", tags=["upload"])


@router.post("/geojson", response_model=UploadResponse)
async def upload_geojson(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename.lower().endswith((".geojson", ".json")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="only .geojson or .json files are accepted",
        )
    content = await file.read()
    try:
        result = store_uploaded_geojson(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UploadResponse(**result)


@router.get("/datasets", response_model=DatasetListResponse)
async def datasets() -> DatasetListResponse:
    return DatasetListResponse(datasets=list_datasets())
