from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from app.utils.geo import feature_collection, haversine_m, line_feature
from app.utils.time import parse_timestamp


def clean_points(
    points: list[dict],
    max_speed_kmh: float = 200,
    max_gap_minutes: float = 30,
) -> tuple[list[dict], list[list[dict]], list[str]]:
    warnings: list[str] = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for point in points:
        grouped[point["user_id"]].append(point)

    cleaned: list[dict] = []
    segments: list[list[dict]] = []
    for user_id, user_points in grouped.items():
        ordered = sorted(user_points, key=lambda item: parse_timestamp(item["timestamp"]))
        seen_timestamps: set[str] = set()
        current_segment: list[dict] = []
        previous: dict | None = None
        for point in ordered:
            if point["timestamp"] in seen_timestamps:
                warnings.append(f"{user_id}: duplicate timestamp dropped {point['timestamp']}")
                continue
            seen_timestamps.add(point["timestamp"])
            point = dict(point)
            point_ts = parse_timestamp(point["timestamp"])
            point["distance_from_prev_m"] = 0.0
            point["seconds_from_prev"] = 0.0
            point["speed_kmh"] = 0.0

            if previous is not None:
                prev_ts = parse_timestamp(previous["timestamp"])
                seconds = max((point_ts - prev_ts).total_seconds(), 0)
                distance_m = haversine_m(previous["lon"], previous["lat"], point["lon"], point["lat"])
                speed_kmh = (distance_m / seconds) * 3.6 if seconds > 0 else 0
                if speed_kmh > max_speed_kmh:
                    warnings.append(
                        f"{user_id}: speed outlier dropped at {point['timestamp']} "
                        f"({speed_kmh:.1f} km/h)"
                    )
                    continue
                if seconds > max_gap_minutes * 60 and current_segment:
                    segments.append(current_segment)
                    current_segment = []
                point["distance_from_prev_m"] = round(distance_m, 3)
                point["seconds_from_prev"] = round(seconds, 3)
                point["speed_kmh"] = round(speed_kmh, 3)

            cleaned.append(point)
            current_segment.append(point)
            previous = point

        if current_segment:
            segments.append(current_segment)

    return cleaned, segments, warnings


def tracks_geojson(segments: list[list[dict]]) -> dict:
    features = []
    for index, segment in enumerate(segments):
        if len(segment) < 2:
            continue
        start_ts = segment[0]["timestamp"]
        end_ts = segment[-1]["timestamp"]
        distance_m = sum(p.get("distance_from_prev_m", 0) for p in segment)
        features.append(
            line_feature(
                segment,
                {
                    "segment_id": f"S{index:04d}",
                    "user_id": segment[0]["user_id"],
                    "track_id": segment[0]["track_id"],
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                    "point_count": len(segment),
                    "distance_m": round(distance_m, 2),
                },
            )
        )
    return feature_collection(features)


def day_key(timestamp: str) -> str:
    return datetime.fromisoformat(timestamp).date().isoformat()
