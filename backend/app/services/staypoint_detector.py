from __future__ import annotations

from collections import defaultdict

from app.utils.geo import feature_collection, haversine_m, median_center, point_feature
from app.utils.time import parse_timestamp


def detect_stay_points(
    points: list[dict],
    dist_threshold_m: float = 200,
    time_threshold_min: float = 20,
) -> list[dict]:
    stays: list[dict] = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for point in points:
        grouped[point["user_id"]].append(point)

    stay_index = 0
    for user_id, user_points in grouped.items():
        ordered = sorted(user_points, key=lambda item: parse_timestamp(item["timestamp"]))
        i = 0
        while i < len(ordered):
            j = i + 1
            found = False
            while j < len(ordered):
                distance = haversine_m(
                    ordered[i]["lon"],
                    ordered[i]["lat"],
                    ordered[j]["lon"],
                    ordered[j]["lat"],
                )
                if distance > dist_threshold_m:
                    arrive = parse_timestamp(ordered[i]["timestamp"])
                    leave = parse_timestamp(ordered[j]["timestamp"])
                    duration_min = (leave - arrive).total_seconds() / 60
                    if duration_min >= time_threshold_min:
                        window = ordered[i : j + 1]
                        lon, lat = median_center(window)
                        stays.append(
                            {
                                "stay_id": f"ST{stay_index:05d}",
                                "user_id": user_id,
                                "track_id": ordered[i]["track_id"],
                                "arrive_ts": ordered[i]["timestamp"],
                                "leave_ts": ordered[j]["timestamp"],
                                "duration_min": round(duration_min, 2),
                                "point_count": len(window),
                                "lon": lon,
                                "lat": lat,
                                "cluster_id": None,
                            }
                        )
                        stay_index += 1
                        i = j
                        found = True
                    break
                j += 1
            if not found:
                i += 1
    return stays


def stay_points_geojson(stays: list[dict]) -> dict:
    return feature_collection([point_feature(stay) for stay in stays])
