from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from app.db.repository import get_analysis, get_dataset, list_analyses, list_datasets
from app.services.file_store import analysis_dir, dataset_dir, read_json
from app.utils.time import parse_timestamp


STAC_VERSION = "1.0.0"


def _api_href(api_base: str, path: str) -> str:
    return f"{api_base.rstrip('/')}/{path.lstrip('/')}"


def _points_for_dataset(dataset_id: str) -> list[dict]:
    path = dataset_dir(dataset_id) / "points.json"
    if not path.exists():
        return []
    return read_json(path)


def _bbox(points: list[dict]) -> list[float]:
    if not points:
        return [0, 0, 0, 0]
    return [
        min(point["lon"] for point in points),
        min(point["lat"] for point in points),
        max(point["lon"] for point in points),
        max(point["lat"] for point in points),
    ]


def _geometry_from_bbox(bbox: list[float]) -> dict:
    west, south, east, north = bbox
    return {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }


def _time_range(points: list[dict]) -> tuple[str | None, str | None]:
    times: list[datetime] = []
    for point in points:
        try:
            times.append(parse_timestamp(point.get("timestamp")))
        except ValueError:
            continue
    if not times:
        return None, None
    times.sort()
    return times[0].isoformat(), times[-1].isoformat()


def _datetime_properties(points: list[dict], fallback: str) -> dict:
    start, end = _time_range(points)
    if start and end:
        return {"datetime": None, "start_datetime": start, "end_datetime": end}
    return {"datetime": fallback}


def _collection_extent(items: list[dict]) -> dict:
    bboxes = [item["bbox"] for item in items if item.get("bbox")]
    datetimes = []
    for item in items:
        props = item.get("properties", {})
        datetimes.extend(value for value in (props.get("start_datetime"), props.get("end_datetime"), props.get("datetime")) if value)
    if bboxes:
        spatial_bbox = [[
            min(bbox[0] for bbox in bboxes),
            min(bbox[1] for bbox in bboxes),
            max(bbox[2] for bbox in bboxes),
            max(bbox[3] for bbox in bboxes),
        ]]
    else:
        spatial_bbox = [[-180, -90, 180, 90]]
    temporal_interval = [[min(datetimes), max(datetimes)]] if datetimes else [[None, None]]
    return {"spatial": {"bbox": spatial_bbox}, "temporal": {"interval": temporal_interval}}


def root_catalog(api_base: str) -> dict:
    return {
        "stac_version": STAC_VERSION,
        "type": "Catalog",
        "id": "webgis-profile",
        "title": "WebGIS 手机轨迹个人画像 STAC Catalog",
        "description": "上传轨迹数据集与轨迹分析结果的 STAC 目录。",
        "links": [
            {"rel": "self", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "child", "href": _api_href(api_base, "stac/collections/datasets"), "type": "application/json", "title": "Uploaded trajectory datasets"},
            {"rel": "child", "href": _api_href(api_base, "stac/collections/analyses"), "type": "application/json", "title": "Trajectory analysis outputs"},
        ],
    }


def collections(api_base: str, user: dict | None = None) -> dict:
    return {
        "collections": [
            collection("datasets", api_base, user=user),
            collection("analyses", api_base, user=user),
        ],
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, "stac/collections"), "type": "application/json"},
        ],
    }


def collection(collection_id: str, api_base: str, user: dict | None = None) -> dict:
    if collection_id == "datasets":
        items = [dataset_item(item["dataset_id"], api_base) for item in list_datasets(500, user=user)]
        title = "Uploaded trajectory datasets"
        description = "用户上传的 GeoJSON、JSON、GPX 轨迹数据集。"
    elif collection_id == "analyses":
        items = [analysis_item(item["analysis_id"], api_base) for item in list_analyses(500, user=user)]
        title = "Trajectory analysis outputs"
        description = "轨迹清洗、停留点、聚类、POI、画像与导出结果。"
    else:
        raise KeyError(collection_id)
    return {
        "stac_version": STAC_VERSION,
        "type": "Collection",
        "id": collection_id,
        "title": title,
        "description": description,
        "license": "proprietary",
        "extent": _collection_extent(items),
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, f"stac/collections/{collection_id}"), "type": "application/json"},
            {"rel": "items", "href": _api_href(api_base, f"stac/collections/{collection_id}/items"), "type": "application/geo+json"},
        ],
    }


def item_collection(collection_id: str, api_base: str, user: dict | None = None) -> dict:
    if collection_id == "datasets":
        features = [dataset_item(item["dataset_id"], api_base) for item in list_datasets(500, user=user)]
    elif collection_id == "analyses":
        features = [analysis_item(item["analysis_id"], api_base) for item in list_analyses(500, user=user)]
    else:
        raise KeyError(collection_id)
    return {
        "type": "FeatureCollection",
        "features": features,
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "collection", "href": _api_href(api_base, f"stac/collections/{collection_id}"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, f"stac/collections/{collection_id}/items"), "type": "application/geo+json"},
        ],
    }


def _bbox_intersects(left: list[float], right: list[float]) -> bool:
    return not (
        left[2] < right[0]
        or left[0] > right[2]
        or left[3] < right[1]
        or left[1] > right[3]
    )


def _item_time_bounds(item: dict) -> tuple[datetime | None, datetime | None]:
    props = item.get("properties", {})
    start_value = props.get("start_datetime") or props.get("datetime")
    end_value = props.get("end_datetime") or props.get("datetime")
    try:
        start = parse_timestamp(start_value) if start_value else None
    except ValueError:
        start = None
    try:
        end = parse_timestamp(end_value) if end_value else start
    except ValueError:
        end = start
    return start, end


def _parse_datetime_filter(value: str | None) -> tuple[datetime | None, datetime | None]:
    if not value:
        return None, None
    if "/" in value:
        start_text, end_text = value.split("/", 1)
        start = parse_timestamp(start_text) if start_text and start_text != ".." else None
        end = parse_timestamp(end_text) if end_text and end_text != ".." else None
        return start, end
    instant = parse_timestamp(value)
    return instant, instant


def _time_intersects(item: dict, datetime_filter: str | None) -> bool:
    filter_start, filter_end = _parse_datetime_filter(datetime_filter)
    if filter_start is None and filter_end is None:
        return True
    item_start, item_end = _item_time_bounds(item)
    if item_start is None and item_end is None:
        return False
    item_end = item_end or item_start
    item_start = item_start or item_end
    if filter_start and item_end and item_end < filter_start:
        return False
    if filter_end and item_start and item_start > filter_end:
        return False
    return True


def _matches_query(item: dict, query: str | None) -> bool:
    if not query:
        return True
    haystack = " ".join([
        item.get("id", ""),
        item.get("collection", ""),
        str(item.get("properties", {})),
        " ".join(item.get("assets", {}).keys()),
    ]).lower()
    return query.lower() in haystack


def search_items(payload: dict[str, Any], api_base: str, user: dict | None = None) -> dict:
    collections_filter = payload.get("collections") or ["datasets", "analyses"]
    if isinstance(collections_filter, str):
        collections_filter = [collections_filter]
    allowed = {"datasets", "analyses"}
    selected_collections = [item for item in collections_filter if item in allowed]
    if not selected_collections:
        selected_collections = ["datasets", "analyses"]

    features: list[dict] = []
    if "datasets" in selected_collections:
        features.extend(dataset_item(item["dataset_id"], api_base) for item in list_datasets(500, user=user))
    if "analyses" in selected_collections:
        features.extend(analysis_item(item["analysis_id"], api_base) for item in list_analyses(500, user=user))

    bbox_filter = payload.get("bbox")
    if bbox_filter:
        bbox_values = [float(value) for value in bbox_filter]
        if len(bbox_values) != 4:
            raise ValueError("bbox must contain exactly four numbers: west,south,east,north")
        features = [item for item in features if _bbox_intersects(item["bbox"], bbox_values)]

    datetime_filter = payload.get("datetime")
    if datetime_filter:
        features = [item for item in features if _time_intersects(item, datetime_filter)]

    query = payload.get("q") or payload.get("query")
    features = [item for item in features if _matches_query(item, query)]

    try:
        limit = int(payload.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, 500))
    features = features[:limit]

    return {
        "type": "FeatureCollection",
        "features": features,
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, "stac/search"), "type": "application/geo+json"},
        ],
        "context": {
            "returned": len(features),
            "limit": limit,
        },
    }


def dataset_item(dataset_id: str, api_base: str) -> dict:
    dataset = get_dataset(dataset_id)
    if dataset is None:
        raise FileNotFoundError(dataset_id)
    points = _points_for_dataset(dataset_id)
    bbox = _bbox(points)
    return {
        "stac_version": STAC_VERSION,
        "type": "Feature",
        "id": dataset_id,
        "collection": "datasets",
        "bbox": bbox,
        "geometry": _geometry_from_bbox(bbox),
        "properties": {
            **_datetime_properties(points, dataset["created_at"]),
            "created": dataset["created_at"],
            "webgis:filename": dataset["filename"],
            "webgis:user_count": dataset["user_count"],
            "webgis:point_count": dataset["point_count"],
            "webgis:warnings": dataset["warnings"],
        },
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "collection", "href": _api_href(api_base, "stac/collections/datasets"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, f"stac/collections/datasets/items/{dataset_id}"), "type": "application/geo+json"},
        ],
        "assets": {
            "raw": {
                "href": _api_href(api_base, f"stac/assets/datasets/{dataset_id}/raw"),
                "title": "Original uploaded trajectory file",
                "roles": ["data"],
            },
            "points": {
                "href": _api_href(api_base, f"stac/assets/datasets/{dataset_id}/points"),
                "title": "Normalized trajectory points",
                "type": "application/json",
                "roles": ["data"],
            },
        },
    }


def analysis_item(analysis_id: str, api_base: str) -> dict:
    analysis = get_analysis(analysis_id)
    if analysis is None:
        raise FileNotFoundError(analysis_id)
    points = _points_for_dataset(analysis["dataset_id"])
    bbox = _bbox(points)
    properties = {
        **_datetime_properties(points, analysis["created_at"]),
        "created": analysis["created_at"],
        "webgis:dataset_id": analysis["dataset_id"],
        "webgis:params": analysis["params"],
        "webgis:summary": analysis["summary"],
    }
    layer_assets = {
        "raw_points": ("raw", "Raw trajectory points"),
        "cleaned_tracks": ("cleaned", "Cleaned trajectory tracks"),
        "cleaned_points": ("cleaned_points", "Cleaned trajectory points"),
        "stay_points": ("stays", "Detected stay points"),
        "stay_points_with_poi": ("stays_with_poi", "Stay points with POI context"),
        "clusters": ("clusters", "Stay point clusters"),
        "routine_clusters": ("routine", "Routine candidate clusters"),
        "poi": ("poi", "OSM POI and building context"),
    }
    assets = {
        key: {
            "href": _api_href(api_base, f"layers/{analysis_id}/{layer_name}"),
            "title": title,
            "type": "application/geo+json",
            "roles": ["data"],
        }
        for key, (layer_name, title) in layer_assets.items()
    }
    assets.update({
        "profile": {
            "href": _api_href(api_base, f"profile/{analysis_id}"),
            "title": "Structured profile JSON",
            "type": "application/json",
            "roles": ["metadata"],
        },
        "export_zip": {
            "href": _api_href(api_base, f"export/{analysis_id}"),
            "title": "All analysis outputs as ZIP",
            "type": "application/zip",
            "roles": ["data"],
        },
    })
    return {
        "stac_version": STAC_VERSION,
        "type": "Feature",
        "id": analysis_id,
        "collection": "analyses",
        "bbox": bbox,
        "geometry": _geometry_from_bbox(bbox),
        "properties": properties,
        "links": [
            {"rel": "root", "href": _api_href(api_base, "stac/catalog"), "type": "application/json"},
            {"rel": "collection", "href": _api_href(api_base, "stac/collections/analyses"), "type": "application/json"},
            {"rel": "self", "href": _api_href(api_base, f"stac/collections/analyses/items/{analysis_id}"), "type": "application/geo+json"},
            {"rel": "derived_from", "href": _api_href(api_base, f"stac/collections/datasets/items/{analysis['dataset_id']}"), "type": "application/geo+json"},
        ],
        "assets": assets,
    }


def dataset_raw_path(dataset_id: str) -> Path:
    metadata_path = dataset_dir(dataset_id) / "metadata.json"
    if not metadata_path.exists():
        raise FileNotFoundError(dataset_id)
    metadata = read_json(metadata_path)
    path = Path(metadata["raw_path"])
    if not path.exists():
        raise FileNotFoundError(str(path))
    return path


def dataset_points_path(dataset_id: str) -> Path:
    path = dataset_dir(dataset_id) / "points.json"
    if not path.exists():
        raise FileNotFoundError(dataset_id)
    return path


def analysis_exists(analysis_id: str) -> bool:
    analysis = get_analysis(analysis_id)
    if analysis is None:
        return False
    return analysis_dir(analysis["dataset_id"], analysis_id).exists()
