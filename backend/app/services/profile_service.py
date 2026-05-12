from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from statistics import mean, pstdev

from app.services.trajectory_cleaner import day_key
from app.utils.geo import haversine_m
from app.utils.time import parse_timestamp


MOTION_BUCKETS = {
    "stationary_or_drift": "静止或低速漂移为主",
    "walking": "步行/慢速移动倾向",
    "running_or_jogging": "跑步或慢跑速度倾向",
    "cycling_or_ebike": "骑行或电动车速度倾向",
    "vehicle": "机动车或公交速度倾向",
    "mixed": "混合移动状态",
    "insufficient": "速度证据不足",
}


def _cluster_by_role(clusters: list[dict], role: str) -> dict | None:
    for cluster in clusters:
        if cluster.get("role") == role:
            return cluster
    return None


def _activity_radius_km(stays: list[dict]) -> float:
    if not stays:
        return 0.0
    center_lon = mean([stay["lon"] for stay in stays])
    center_lat = mean([stay["lat"] for stay in stays])
    distances = sorted(
        haversine_m(center_lon, center_lat, stay["lon"], stay["lat"]) / 1000 for stay in stays
    )
    index = min(len(distances) - 1, int(len(distances) * 0.8))
    return round(distances[index], 3)


def _daily_distance_km(cleaned_points: list[dict]) -> float:
    grouped: dict[str, float] = defaultdict(float)
    for point in cleaned_points:
        grouped[day_key(point["timestamp"])] += point.get("distance_from_prev_m", 0.0)
    if not grouped:
        return 0.0
    return round(mean(grouped.values()) / 1000, 3)


def _regularity_score(stays: list[dict]) -> float:
    if len(stays) < 3:
        return 0.0
    active_days = {day_key(stay["arrive_ts"]) for stay in stays}
    if len(active_days) < 2:
        return 0.0
    arrival_minutes = [
        parse_timestamp(stay["arrive_ts"]).hour * 60 + parse_timestamp(stay["arrive_ts"]).minute
        for stay in stays
    ]
    spread = pstdev(arrival_minutes) if len(arrival_minutes) > 1 else 0
    score = max(0.0, 1.0 - spread / (12 * 60))
    return round(score, 3)


def _percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * ratio
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    if lower == upper:
        return round(ordered[lower], 3)
    fraction = position - lower
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction, 3)


def _motion_bucket(speed_kmh: float) -> str:
    if speed_kmh < 1:
        return "stationary_or_drift"
    if speed_kmh < 6.5:
        return "walking"
    if speed_kmh < 12.5:
        return "running_or_jogging"
    if speed_kmh < 25:
        return "cycling_or_ebike"
    return "vehicle"


def _empty_speed_ratios() -> dict[str, float]:
    return {
        "stationary_or_drift": 0.0,
        "walking": 0.0,
        "running_or_jogging": 0.0,
        "cycling_or_ebike": 0.0,
        "vehicle": 0.0,
    }


def _speed_profile(cleaned_points: list[dict]) -> dict:
    intervals = [
        point
        for point in cleaned_points
        if (point.get("seconds_from_prev") or 0) > 0 and point.get("speed_kmh") is not None
    ]
    if not intervals:
        return {
            "dominant_motion_state": MOTION_BUCKETS["insufficient"],
            "interval_count": 0,
            "moving_interval_count": 0,
            "moving_duration_min": 0.0,
            "total_interval_duration_min": 0.0,
            "avg_speed_kmh": 0.0,
            "median_speed_kmh": 0.0,
            "p85_speed_kmh": 0.0,
            "max_speed_kmh": 0.0,
            "speed_bucket_ratios": _empty_speed_ratios(),
            "evidence": ["有效相邻轨迹点不足，无法稳定判断运动速度。"],
        }

    speeds = [float(point.get("speed_kmh") or 0) for point in intervals]
    total_seconds = sum(float(point.get("seconds_from_prev") or 0) for point in intervals)
    total_distance_m = sum(float(point.get("distance_from_prev_m") or 0) for point in intervals)
    bucket_seconds = _empty_speed_ratios()

    moving_interval_count = 0
    moving_seconds = 0.0
    for point in intervals:
        speed = float(point.get("speed_kmh") or 0)
        seconds = float(point.get("seconds_from_prev") or 0)
        bucket = _motion_bucket(speed)
        bucket_seconds[bucket] += seconds
        if speed >= 1:
            moving_interval_count += 1
            moving_seconds += seconds

    if total_seconds <= 0:
        total_seconds = 1
    ratios = {
        key: round(seconds / total_seconds, 3)
        for key, seconds in bucket_seconds.items()
    }
    dominant_bucket = max(ratios, key=ratios.get)
    moving_ratios = [
        ratios["walking"],
        ratios["running_or_jogging"],
        ratios["cycling_or_ebike"],
        ratios["vehicle"],
    ]
    if ratios[dominant_bucket] < 0.45 and sum(1 for value in moving_ratios if value >= 0.2) >= 2:
        dominant_bucket = "mixed"

    avg_speed = (total_distance_m / total_seconds) * 3.6
    dominant_state = MOTION_BUCKETS[dominant_bucket]
    evidence = [
        f"有效速度区间 {len(intervals)} 个，移动区间 {moving_interval_count} 个",
        f"平均速度 {avg_speed:.2f} km/h，中位速度 {_percentile(speeds, 0.5)} km/h",
        (
            "速度段占比："
            f"低速/漂移 {ratios['stationary_or_drift'] * 100:.1f}%，"
            f"步行 {ratios['walking'] * 100:.1f}%，"
            f"跑步/慢跑 {ratios['running_or_jogging'] * 100:.1f}%，"
            f"骑行/电动车 {ratios['cycling_or_ebike'] * 100:.1f}%，"
            f"机动车/公交 {ratios['vehicle'] * 100:.1f}%"
        ),
    ]

    return {
        "dominant_motion_state": dominant_state,
        "interval_count": len(intervals),
        "moving_interval_count": moving_interval_count,
        "moving_duration_min": round(moving_seconds / 60, 2),
        "total_interval_duration_min": round(total_seconds / 60, 2),
        "avg_speed_kmh": round(avg_speed, 3),
        "median_speed_kmh": _percentile(speeds, 0.5),
        "p85_speed_kmh": _percentile(speeds, 0.85),
        "max_speed_kmh": round(max(speeds), 3),
        "speed_bucket_ratios": ratios,
        "evidence": evidence,
    }


def _poi_context(matches: Iterable[dict]) -> dict:
    grouped: dict[str, dict] = {}
    for match in matches:
        poi_id = match.get("poi_id")
        if not poi_id:
            continue
        item = grouped.setdefault(
            poi_id,
            {
                "poi_id": poi_id,
                "match_kind": match.get("match_kind", "stay_point"),
                "name": match.get("name"),
                "osm_names": match.get("osm_names", {}),
                "address": match.get("address"),
                "category": match.get("category"),
                "category_group": match.get("category_group"),
                "geometry_type": match.get("geometry_type"),
                "is_area": match.get("is_area", False),
                "area_m2": match.get("area_m2"),
                "min_distance_m": match.get("distance_m"),
                "weighted_duration_min": 0.0,
                "stay_count": 0,
                "sample_count": 0,
            },
        )
        item["weighted_duration_min"] += match.get("duration_min", 0) or 0
        item["stay_count"] += 1 if match.get("duration_min") else 0
        item["sample_count"] += match.get("sample_count", 0) or 0
        distance_m = match.get("distance_m")
        if distance_m is not None:
            current_distance = item.get("min_distance_m")
            item["min_distance_m"] = (
                distance_m if current_distance is None else min(current_distance, distance_m)
            )

    top_pois = sorted(
        grouped.values(),
        key=lambda item: (
            -item["weighted_duration_min"],
            -item["sample_count"],
            item.get("min_distance_m") if item.get("min_distance_m") is not None else 999999,
        ),
    )[:12]

    for item in top_pois:
        item["weighted_duration_min"] = round(item["weighted_duration_min"], 2)
        if item.get("min_distance_m") is not None:
            item["min_distance_m"] = round(item["min_distance_m"], 2)

    building_areas = [
        item
        for item in top_pois
        if item.get("is_area") or item.get("geometry_type") in {"Polygon", "MultiPolygon"}
    ][:8]

    return {
        "matched_poi_count": len(grouped),
        "top_pois": top_pois,
        "building_areas": building_areas,
    }


def build_profile(
    analysis_id: str,
    dataset_id: str,
    cleaned_points: list[dict],
    stays: list[dict],
    clusters: list[dict],
    top_poi_categories: list[dict] | None = None,
    poi_matches: list[dict] | None = None,
) -> dict:
    home = _cluster_by_role(clusters, "home_candidate")
    work = _cluster_by_role(clusters, "work_or_school_candidate")
    activity_radius = _activity_radius_km(stays)
    daily_distance = _daily_distance_km(cleaned_points)
    regularity = _regularity_score(stays)
    motion_state = _speed_profile(cleaned_points)
    routine_area_count = sum(1 for cluster in clusters if cluster.get("is_routine_area"))

    weekend_duration = sum(c["weekend_duration_min"] for c in clusters)
    weekday_duration = sum(c["weekday_day_duration_min"] for c in clusters)
    weekend_difference = round(
        weekend_duration / weekday_duration,
        3,
    ) if weekday_duration else 0.0

    labels: list[dict] = []
    if home:
        labels.append(
            {
                "name": "夜间高频停留区域稳定",
                "evidence": [
                    f"{home['cluster_id']} 夜间停留 {home['night_duration_min']} 分钟",
                    f"{home['cluster_id']} 访问 {home['visit_count']} 次",
                ],
            }
        )
    if work:
        labels.append(
            {
                "name": "工作日白天存在规律活动区域",
                "evidence": [
                    f"{work['cluster_id']} 工作日白天停留 {work['weekday_day_duration_min']} 分钟",
                    f"{work['cluster_id']} 访问 {work['visit_count']} 次",
                ],
            }
        )
    if regularity >= 0.65:
        labels.append(
            {
                "name": "出行时间较规律",
                "evidence": [f"停留点到达时间规律性评分 {regularity}"],
            }
        )
    if motion_state["interval_count"] > 0:
        labels.append(
            {
                "name": f"运动状态：{motion_state['dominant_motion_state']}",
                "evidence": motion_state["evidence"],
            }
        )

    top_poi_categories = top_poi_categories or []
    if top_poi_categories:
        first = top_poi_categories[0]
        if first["weighted_duration_min"] > 0:
            names = "、".join(first.get("top_names") or [])
            name_hint = f"，代表地点：{names}" if names else ""
            labels.append(
                {
                    "name": "存在可解释的兴趣点偏好",
                    "evidence": [
                        f"{first.get('category_group', first['category'])}（{first['category']}）按停留时长加权最高{name_hint}",
                        f"加权停留 {first['weighted_duration_min']} 分钟",
                    ],
                }
            )

    commute_km = None
    if home and work:
        commute_km = round(haversine_m(home["lon"], home["lat"], work["lon"], work["lat"]) / 1000, 3)

    return {
        "analysis_id": analysis_id,
        "dataset_id": dataset_id,
        "metrics": {
            "activity_radius_km": activity_radius,
            "daily_distance_km_mean": daily_distance,
            "regularity_score": regularity,
            "commute_distance_km": commute_km,
            "weekend_difference": weekend_difference,
            "stay_point_count": len(stays),
            "cluster_count": len(clusters),
            "routine_area_count": routine_area_count,
            "cleaned_point_count": len(cleaned_points),
            "avg_speed_kmh": motion_state["avg_speed_kmh"],
            "median_speed_kmh": motion_state["median_speed_kmh"],
            "p85_speed_kmh": motion_state["p85_speed_kmh"],
            "max_speed_kmh": motion_state["max_speed_kmh"],
        },
        "motion_state": motion_state,
        "candidates": {
            "home_candidate": home,
            "work_or_school_candidate": work,
        },
        "labels": labels,
        "top_poi_categories": top_poi_categories,
        "poi_context": _poi_context(poi_matches or []),
        "privacy_notice": "结果基于轨迹统计特征生成，只展示候选活动区域，不输出精确住址或敏感属性。",
    }
