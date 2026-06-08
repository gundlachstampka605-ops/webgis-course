from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse

from app.services import stac_service
from app.db.repository import user_can_access_analysis, user_can_access_dataset
from app.services.auth_service import require_user

router = APIRouter(prefix="/stac", tags=["stac"])


def _api_base(request: Request) -> str:
    return str(request.base_url).rstrip("/") + "/api"


def _json(data: dict) -> JSONResponse:
    return JSONResponse(data)


@router.get("/catalog")
async def catalog(request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    return _json(stac_service.root_catalog(_api_base(request)))


@router.get("/collections")
async def collections(request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    return _json(stac_service.collections(_api_base(request), user=user))


@router.get("/collections/{collection_id}")
async def collection(collection_id: str, request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    try:
        return _json(stac_service.collection(collection_id, _api_base(request), user=user))
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"unknown STAC collection: {collection_id}") from exc


@router.get("/collections/{collection_id}/items")
async def items(collection_id: str, request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    try:
        return _json(stac_service.item_collection(collection_id, _api_base(request), user=user))
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"unknown STAC collection: {collection_id}") from exc


@router.post("/search")
async def search(payload: dict, request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    try:
        return _json(stac_service.search_items(payload, _api_base(request), user=user))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/collections/datasets/items/{dataset_id}")
async def dataset_item(dataset_id: str, request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    if not user_can_access_dataset(user, dataset_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该数据集")
    try:
        return _json(stac_service.dataset_item(dataset_id, _api_base(request)))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"dataset not found: {dataset_id}") from exc


@router.get("/collections/analyses/items/{analysis_id}")
async def analysis_item(analysis_id: str, request: Request, user: dict = Depends(require_user)) -> JSONResponse:
    if not user_can_access_analysis(user, analysis_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该分析结果")
    try:
        return _json(stac_service.analysis_item(analysis_id, _api_base(request)))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"analysis not found: {analysis_id}") from exc


@router.get("/assets/datasets/{dataset_id}/raw")
async def dataset_raw_asset(dataset_id: str, user: dict = Depends(require_user)) -> FileResponse:
    if not user_can_access_dataset(user, dataset_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该数据集")
    try:
        path = stac_service.dataset_raw_path(dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"dataset raw file not found: {dataset_id}") from exc
    media_type = "application/gpx+xml" if path.suffix.lower() == ".gpx" else "application/geo+json"
    return FileResponse(path, media_type=media_type, filename=Path(path).name)


@router.get("/assets/datasets/{dataset_id}/points")
async def dataset_points_asset(dataset_id: str, user: dict = Depends(require_user)) -> FileResponse:
    if not user_can_access_dataset(user, dataset_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该数据集")
    try:
        path = stac_service.dataset_points_path(dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"dataset points not found: {dataset_id}") from exc
    return FileResponse(path, media_type="application/json", filename=f"{dataset_id}_points.json")
