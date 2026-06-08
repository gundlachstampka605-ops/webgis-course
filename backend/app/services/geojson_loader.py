from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from uuid import uuid4

from app.config import get_settings
from app.db.repository import save_dataset
from app.services.file_store import dataset_dir, ensure_data_dirs, write_json
from app.services.mongo_store import save_dataset_document
from app.utils.geo import validate_lon_lat
from app.utils.time import parse_timestamp, to_iso


def _timestamp_value(properties: dict) -> object:
    if properties.get("timestamp"):
        return properties.get("timestamp")
    if properties.get("time"):
        return properties.get("time")
    time_long = properties.get("time_long")
    if time_long is not None:
        try:
            seconds = float(time_long) / 1000
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid time_long: {time_long}") from exc
        from datetime import datetime, timezone

        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat()
    return None


def _extra_point_properties(properties: dict) -> dict:
    optional_keys = ("altitude", "bearing", "speed", "provider")
    return {key: properties.get(key) for key in optional_keys if key in properties}


def _normalize_point_feature(feature: dict, index: int, warnings: list[str]) -> dict | None:
    geometry = feature.get("geometry") or {}
    properties = feature.get("properties") or {}
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        warnings.append(f"feature {index}: Point coordinates missing")
        return None
    try:
        lon, lat = validate_lon_lat(coords[0], coords[1])
        ts = parse_timestamp(_timestamp_value(properties))
    except ValueError as exc:
        warnings.append(f"feature {index}: {exc}")
        return None
    point = {
        "point_id": f"P{index:06d}",
        "user_id": str(properties.get("user_id") or "default_user"),
        "track_id": str(properties.get("track_id") or "default_track"),
        "timestamp": to_iso(ts),
        "lon": lon,
        "lat": lat,
        "accuracy": properties.get("accuracy"),
        "source": properties.get("source") or "geojson_point",
    }
    point.update(_extra_point_properties(properties))
    return point


def _normalize_line_feature(feature: dict, index: int, warnings: list[str]) -> list[dict]:
    geometry = feature.get("geometry") or {}
    properties = feature.get("properties") or {}
    coords = geometry.get("coordinates")
    timestamps = properties.get("timestamps")
    if not isinstance(coords, list) or not isinstance(timestamps, list):
        warnings.append(f"feature {index}: LineString requires coordinates and timestamps arrays")
        return []
    if len(coords) != len(timestamps):
        warnings.append(f"feature {index}: coordinates and timestamps length mismatch")
        return []

    points: list[dict] = []
    for offset, (coord, timestamp) in enumerate(zip(coords, timestamps)):
        if not isinstance(coord, list) or len(coord) < 2:
            warnings.append(f"feature {index}.{offset}: coordinate missing")
            continue
        try:
            lon, lat = validate_lon_lat(coord[0], coord[1])
            ts = parse_timestamp(timestamp)
        except ValueError as exc:
            warnings.append(f"feature {index}.{offset}: {exc}")
            continue
        point = {
            "point_id": f"P{index:04d}_{offset:04d}",
            "user_id": str(properties.get("user_id") or "default_user"),
            "track_id": str(properties.get("track_id") or f"track_{index}"),
            "timestamp": to_iso(ts),
            "lon": lon,
            "lat": lat,
            "accuracy": properties.get("accuracy"),
            "source": "geojson_linestring",
        }
        point.update(_extra_point_properties(properties))
        points.append(point)
    return points


def normalize_geojson(content: bytes) -> tuple[list[dict], list[str], dict]:
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("uploaded file must be valid UTF-8 GeoJSON") from exc
    if payload.get("type") != "FeatureCollection":
        raise ValueError("only GeoJSON FeatureCollection is supported")

    warnings: list[str] = []
    points: list[dict] = []
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("FeatureCollection.features must be an array")

    for index, feature in enumerate(features):
        if not isinstance(feature, dict):
            warnings.append(f"feature {index}: feature must be an object")
            continue
        geometry_type = (feature.get("geometry") or {}).get("type")
        if geometry_type == "Point":
            point = _normalize_point_feature(feature, index, warnings)
            if point is not None:
                points.append(point)
        elif geometry_type == "LineString":
            points.extend(_normalize_line_feature(feature, index, warnings))
        else:
            warnings.append(f"feature {index}: unsupported geometry type {geometry_type}")

    if not points:
        raise ValueError("no valid trajectory points found")
    return points, warnings, payload


def _xml_text(element: ET.Element, local_name: str) -> str | None:
    for child in element:
        if child.tag.rsplit("}", 1)[-1] == local_name:
            return child.text
    return None


def _gpx_extension_values(track_point: ET.Element) -> dict:
    values: dict[str, object] = {}
    for element in track_point.iter():
        local_name = element.tag.rsplit("}", 1)[-1]
        if local_name not in {"hr", "cadence", "distance", "speed"} or element.text is None:
            continue
        try:
            number = float(element.text)
        except ValueError:
            continue
        values[{"hr": "heart_rate"}.get(local_name, local_name)] = int(number) if number.is_integer() else number
    return values


def normalize_gpx(content: bytes) -> tuple[list[dict], list[str], bytes]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError("uploaded file must be valid GPX XML") from exc

    warnings: list[str] = []
    points: list[dict] = []
    track_index = 0
    for track in root.iter():
        if track.tag.rsplit("}", 1)[-1] != "trk":
            continue
        track_name = _xml_text(track, "name") or f"track_{track_index}"
        point_index = 0
        for track_point in track.iter():
            if track_point.tag.rsplit("}", 1)[-1] != "trkpt":
                continue
            try:
                lon, lat = validate_lon_lat(track_point.attrib.get("lon"), track_point.attrib.get("lat"))
                ts = parse_timestamp(_xml_text(track_point, "time"))
            except ValueError as exc:
                warnings.append(f"track {track_index} point {point_index}: {exc}")
                point_index += 1
                continue

            point = {
                "point_id": f"P{track_index:04d}_{point_index:06d}",
                "user_id": "default_user",
                "track_id": track_name,
                "timestamp": to_iso(ts),
                "lon": lon,
                "lat": lat,
                "accuracy": None,
                "source": "gpx_trackpoint",
            }
            ele = _xml_text(track_point, "ele")
            if ele is not None:
                try:
                    point["altitude"] = float(ele)
                except ValueError:
                    warnings.append(f"track {track_index} point {point_index}: invalid elevation {ele}")
            point.update(_gpx_extension_values(track_point))
            points.append(point)
            point_index += 1
        track_index += 1

    if not points:
        raise ValueError("no valid GPX track points found")
    return points, warnings, content


def store_uploaded_geojson(filename: str, content: bytes) -> dict:
    return store_uploaded_trajectory(filename, content)


def store_uploaded_trajectory(filename: str, content: bytes, owner_user_id: str = "admin") -> dict:
    ensure_data_dirs()
    settings = get_settings()
    suffix = Path(filename).suffix.lower()
    if suffix == ".gpx":
        points, warnings, raw_payload = normalize_gpx(content)
    else:
        points, warnings, raw_payload = normalize_geojson(content)
    dataset_id = f"D{uuid4().hex[:12]}"
    users = sorted({p["user_id"] for p in points})

    raw_path = settings.raw_geojson_dir / f"{dataset_id}_{Path(filename).name}"
    if suffix == ".gpx":
        raw_path.write_bytes(raw_payload)
    else:
        write_json(raw_path, raw_payload)

    out_dir = dataset_dir(dataset_id)
    write_json(out_dir / "points.json", points)
    write_json(
        out_dir / "metadata.json",
        {
            "dataset_id": dataset_id,
            "filename": filename,
            "raw_path": str(raw_path),
            "user_count": len(users),
            "point_count": len(points),
            "warnings": warnings,
        },
    )
    save_dataset(dataset_id, filename, len(users), len(points), warnings, user_id=owner_user_id)
    save_dataset_document(dataset_id, filename, points, warnings, str(raw_path), owner_user_id=owner_user_id)
    return {
        "dataset_id": dataset_id,
        "user_count": len(users),
        "point_count": len(points),
        "warnings": warnings,
    }
