from pathlib import Path
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse, JSONResponse, Response

from app.db.repository import get_analysis
from app.schemas.api_models import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatRequest,
    ChatResponse,
    ReportRequest,
    ReportResponse,
)
from app.services.analysis_service import run_analysis
from app.services.file_store import analysis_dir, read_json
from app.services.llm_service import answer_question, generate_report, llm_status

router = APIRouter(tags=["analysis"])

LAYER_FILES = {
    "raw": "raw_points.geojson",
    "cleaned": "cleaned_tracks.geojson",
    "cleaned_points": "cleaned_points.geojson",
    "stays": "stay_points.geojson",
    "stays_with_poi": "stay_points_with_poi.geojson",
    "clusters": "clusters.geojson",
    "routine": "routine_clusters.geojson",
    "poi": "poi.geojson",
}


@router.post("/analyze/{dataset_id}", response_model=AnalyzeResponse)
async def analyze(dataset_id: str, params: AnalyzeRequest) -> AnalyzeResponse:
    try:
        result = await run_analysis(dataset_id, params)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AnalyzeResponse(**result)


def _analysis_output_file(analysis_id: str, filename: str) -> Path:
    analysis = get_analysis(analysis_id)
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"analysis not found: {analysis_id}",
        )
    path = analysis_dir(analysis["dataset_id"], analysis_id) / filename
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"analysis output not found: {filename}",
        )
    return path


@router.get("/layers/{analysis_id}/{layer_name}")
async def get_layer(analysis_id: str, layer_name: str) -> JSONResponse:
    filename = LAYER_FILES.get(layer_name)
    if filename is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"unknown layer: {layer_name}",
        )
    return JSONResponse(read_json(_analysis_output_file(analysis_id, filename)))


@router.get("/profile/{analysis_id}")
async def get_profile(analysis_id: str) -> JSONResponse:
    return JSONResponse(read_json(_analysis_output_file(analysis_id, "profile.json")))


@router.get("/llm/status")
async def get_llm_status() -> JSONResponse:
    return JSONResponse(llm_status())


@router.post("/profile/{analysis_id}/report", response_model=ReportResponse)
async def report(analysis_id: str, payload: ReportRequest | None = None) -> ReportResponse:
    profile = read_json(_analysis_output_file(analysis_id, "profile.json"))
    report_text = await generate_report(profile, provider=payload.provider if payload else "auto")
    return ReportResponse(analysis_id=analysis_id, report_text=report_text)


@router.post("/chat/{analysis_id}", response_model=ChatResponse)
async def chat(analysis_id: str, payload: ChatRequest) -> ChatResponse:
    profile = read_json(_analysis_output_file(analysis_id, "profile.json"))
    history = [item.model_dump() for item in payload.history]
    answer, refs = await answer_question(
        profile,
        payload.question,
        history=history,
        provider=payload.provider,
    )
    return ChatResponse(analysis_id=analysis_id, answer=answer, evidence_refs=refs)


@router.get("/export/{analysis_id}")
async def export_analysis(analysis_id: str) -> Response:
    analysis = get_analysis(analysis_id)
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"analysis not found: {analysis_id}",
        )
    out_dir = analysis_dir(analysis["dataset_id"], analysis_id)
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as zip_file:
        for path in out_dir.iterdir():
            if path.is_file():
                zip_file.write(path, arcname=path.name)
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{analysis_id}_analysis.zip"'},
    )


@router.get("/export/{analysis_id}/profile")
async def export_profile(analysis_id: str) -> FileResponse:
    return FileResponse(_analysis_output_file(analysis_id, "profile.json"))
