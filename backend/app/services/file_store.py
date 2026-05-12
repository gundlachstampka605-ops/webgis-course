import json
from pathlib import Path
from typing import Any

from app.config import get_settings


def ensure_data_dirs() -> None:
    settings = get_settings()
    for path in (settings.raw_geojson_dir, settings.processed_dir, settings.cache_osm_dir):
        path.mkdir(parents=True, exist_ok=True)


def dataset_dir(dataset_id: str) -> Path:
    path = get_settings().processed_dir / dataset_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def analysis_dir(dataset_id: str, analysis_id: str) -> Path:
    path = dataset_dir(dataset_id) / analysis_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
