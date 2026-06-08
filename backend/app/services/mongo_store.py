from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


def mongo_enabled() -> bool:
    return bool(get_settings().mongodb_url)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _database():
    settings = get_settings()
    if not settings.mongodb_url:
        return None
    try:
        from pymongo import MongoClient
    except ImportError:
        logger.warning("MongoDB is configured but pymongo is not installed")
        return None

    try:
        client = MongoClient(settings.mongodb_url, serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        return client[settings.mongodb_db]
    except Exception as exc:
        logger.warning("MongoDB connection failed: %s", exc)
        return None


def init_mongo_indexes() -> None:
    db = _database()
    if db is None:
        return

    db.datasets.create_index("dataset_id", unique=True)
    db.datasets.create_index("user_id")
    db.datasets.create_index([("user_ids", 1), ("created_at", -1)])
    db.datasets.create_index("created_at")

    db.trajectory_points.create_index([("dataset_id", 1), ("timestamp", 1)])
    db.trajectory_points.create_index([("user_id", 1), ("dataset_id", 1)])
    db.trajectory_points.create_index([("location", "2dsphere")])

    db.analyses.create_index("analysis_id", unique=True)
    db.analyses.create_index("user_id")
    db.analyses.create_index([("dataset_id", 1), ("created_at", -1)])
    db.analyses.create_index("created_at")
    db.datasets.update_many({"user_id": {"$exists": False}}, {"$set": {"user_id": "admin"}})
    db.trajectory_points.update_many({"owner_user_id": {"$exists": False}}, {"$set": {"owner_user_id": "admin"}})
    db.analyses.update_many({"user_id": {"$exists": False}}, {"$set": {"user_id": "admin"}})


def save_dataset_document(
    dataset_id: str,
    filename: str,
    points: list[dict[str, Any]],
    warnings: list[str],
    raw_path: str,
    owner_user_id: str = "admin",
) -> None:
    db = _database()
    if db is None:
        return

    user_ids = sorted({str(point.get("user_id") or "default_user") for point in points})
    timestamps = [point.get("timestamp") for point in points if point.get("timestamp")]
    lngs = [point["lon"] for point in points if "lon" in point]
    lats = [point["lat"] for point in points if "lat" in point]
    bbox = [min(lngs), min(lats), max(lngs), max(lats)] if lngs and lats else None
    created_at = _utc_now_iso()

    db.datasets.update_one(
        {"dataset_id": dataset_id},
        {
            "$set": {
                "dataset_id": dataset_id,
                "filename": filename,
                "user_id": owner_user_id,
                "raw_path": raw_path,
                "user_ids": user_ids,
                "user_count": len(user_ids),
                "point_count": len(points),
                "warnings": warnings,
                "bbox": bbox,
                "started_at": min(timestamps) if timestamps else None,
                "ended_at": max(timestamps) if timestamps else None,
                "updated_at": created_at,
            },
            "$setOnInsert": {"created_at": created_at},
        },
        upsert=True,
    )

    if points:
        db.trajectory_points.delete_many({"dataset_id": dataset_id})
        docs = []
        for point in points:
            lon = point.get("lon")
            lat = point.get("lat")
            doc = {
                **point,
                "dataset_id": dataset_id,
                "owner_user_id": owner_user_id,
                "location": {
                    "type": "Point",
                    "coordinates": [lon, lat],
                },
            }
            docs.append(doc)
        db.trajectory_points.insert_many(docs, ordered=False)


def save_analysis_document(
    analysis_id: str,
    dataset_id: str,
    params: dict[str, Any],
    summary: dict[str, Any],
    profile: dict[str, Any],
    output_dir: str,
    owner_user_id: str = "admin",
) -> None:
    db = _database()
    if db is None:
        return

    created_at = _utc_now_iso()
    db.analyses.update_one(
        {"analysis_id": analysis_id},
        {
            "$set": {
                "analysis_id": analysis_id,
                "dataset_id": dataset_id,
                "user_id": owner_user_id,
                "params": params,
                "summary": summary,
                "profile": profile,
                "output_dir": output_dir,
                "updated_at": created_at,
            },
            "$setOnInsert": {"created_at": created_at},
        },
        upsert=True,
    )
