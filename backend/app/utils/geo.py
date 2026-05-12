from math import asin, cos, radians, sin, sqrt
from statistics import median
from typing import Iterable

from shapely.geometry import LineString, Point, mapping
from shapely.ops import transform
from pyproj import Transformer


EARTH_RADIUS_M = 6_371_008.8
TO_METER = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform
TO_WGS84 = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True).transform


def validate_lon_lat(lon: object, lat: object) -> tuple[float, float]:
    try:
        lon_f = float(lon)
        lat_f = float(lat)
    except (TypeError, ValueError) as exc:
        raise ValueError("coordinate values must be numbers") from exc
    if not -180 <= lon_f <= 180:
        raise ValueError(f"longitude out of range: {lon_f}")
    if not -90 <= lat_f <= 90:
        raise ValueError(f"latitude out of range: {lat_f}")
    return lon_f, lat_f


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    dlon = radians(lon2 - lon1)
    dlat = radians(lat2 - lat1)
    lat1_r = radians(lat1)
    lat2_r = radians(lat2)
    a = sin(dlat / 2) ** 2 + cos(lat1_r) * cos(lat2_r) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


def median_center(points: Iterable[dict]) -> tuple[float, float]:
    items = list(points)
    return median([p["lon"] for p in items]), median([p["lat"] for p in items])


def point_buffer_geojson(lon: float, lat: float, radius_m: float) -> dict:
    point_m = transform(TO_METER, Point(lon, lat))
    buffer_wgs84 = transform(TO_WGS84, point_m.buffer(radius_m))
    return mapping(buffer_wgs84)


def point_feature(point: dict, properties: dict | None = None) -> dict:
    props = {k: v for k, v in point.items() if k not in {"lon", "lat"}}
    if properties:
        props.update(properties)
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [point["lon"], point["lat"]]},
        "properties": props,
    }


def line_feature(points: list[dict], properties: dict | None = None) -> dict:
    return {
        "type": "Feature",
        "geometry": mapping(LineString([(p["lon"], p["lat"]) for p in points])),
        "properties": properties or {},
    }


def feature_collection(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}
