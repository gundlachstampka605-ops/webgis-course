from __future__ import annotations

from collections import defaultdict
from math import radians

import numpy as np
from sklearn.cluster import DBSCAN

from app.utils.geo import EARTH_RADIUS_M, feature_collection, point_feature
from app.utils.time import parse_timestamp


def _is_night(timestamp: str) -> bool:
    hour = parse_timestamp(timestamp).hour
    return hour >= 22 or hour < 6


def _is_weekday_day(timestamp: str) -> bool:
    ts = parse_timestamp(timestamp)
    return ts.weekday() < 5 and 9 <= ts.hour < 17


def _is_weekend(timestamp: str) -> bool:
    return parse_timestamp(timestamp).weekday() >= 5


def cluster_stay_points(
    stays: list[dict],
    eps_m: float = 300,
    min_samples: int = 2,
    routine_min_visits: int = 2,
    routine_min_duration_min: float = 60,
) -> tuple[list[dict], list[dict]]:
    if not stays:
        return [], []

    clustered_stays = [dict(stay) for stay in stays]
    coords_rad = np.array([[radians(stay["lat"]), radians(stay["lon"])] for stay in stays])
    labels = DBSCAN(
        eps=eps_m / EARTH_RADIUS_M,
        min_samples=min_samples,
        metric="haversine",
    ).fit_predict(coords_rad)

    cluster_members: dict[int, list[dict]] = defaultdict(list)
    for stay, label in zip(clustered_stays, labels):
        cluster_id = None if label == -1 else f"C{label:03d}"
        stay["cluster_id"] = cluster_id
        if label != -1:
            cluster_members[int(label)].append(stay)

    clusters: list[dict] = []
    for label, members in sorted(cluster_members.items()):
        total_duration = sum(m["duration_min"] for m in members)
        night_duration = sum(m["duration_min"] for m in members if _is_night(m["arrive_ts"]))
        weekday_day_duration = sum(
            m["duration_min"] for m in members if _is_weekday_day(m["arrive_ts"])
        )
        weekend_duration = sum(m["duration_min"] for m in members if _is_weekend(m["arrive_ts"]))
        is_routine_area = (
            len(members) >= routine_min_visits
            and total_duration >= routine_min_duration_min
        )
        clusters.append(
            {
                "cluster_id": f"C{label:03d}",
                "user_id": members[0]["user_id"],
                "lon": sum(m["lon"] for m in members) / len(members),
                "lat": sum(m["lat"] for m in members) / len(members),
                "visit_count": len(members),
                "total_duration_min": round(total_duration, 2),
                "night_duration_min": round(night_duration, 2),
                "weekday_day_duration_min": round(weekday_day_duration, 2),
                "weekend_duration_min": round(weekend_duration, 2),
                "is_routine_area": is_routine_area,
                "routine_min_visits": routine_min_visits,
                "routine_min_duration_min": routine_min_duration_min,
                "area_type": "常驻候选区域" if is_routine_area else "短暂停留聚类",
                "role": "unknown",
            }
        )

    return clustered_stays, clusters


def assign_cluster_roles(clusters: list[dict]) -> list[dict]:
    if not clusters:
        return []
    result = [dict(cluster) for cluster in clusters]
    routine_candidates = [cluster for cluster in result if cluster.get("is_routine_area")]
    if not routine_candidates:
        return result
    home = max(routine_candidates, key=lambda c: (c["night_duration_min"], c["visit_count"]))
    if home["night_duration_min"] >= 60:
        home["role"] = "home_candidate"
    work_candidates = [c for c in routine_candidates if c["cluster_id"] != home["cluster_id"]]
    if work_candidates:
        work = max(work_candidates, key=lambda c: (c["weekday_day_duration_min"], c["visit_count"]))
        if work["weekday_day_duration_min"] >= 60:
            work["role"] = "work_or_school_candidate"
    return result


def clusters_geojson(clusters: list[dict]) -> dict:
    return feature_collection([point_feature(cluster) for cluster in clusters])
