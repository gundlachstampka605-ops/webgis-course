from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from typing import Any

import httpx
from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.ops import transform

from app.config import get_settings
from app.services.file_store import read_json, write_json
from app.utils.geo import TO_METER, feature_collection, haversine_m


TAG_KEYS = (
    "amenity",
    "shop",
    "public_transport",
    "leisure",
    "tourism",
    "office",
    "healthcare",
    "emergency",
    "railway",
    "highway",
    "building",
    "landuse",
)

POINT_TAG_KEYS = (
    "amenity",
    "shop",
    "public_transport",
    "leisure",
    "tourism",
    "office",
    "healthcare",
    "emergency",
    "railway",
    "highway",
)

AREA_TAG_KEYS = (
    "building",
    "landuse",
    "amenity",
    "shop",
    "leisure",
    "tourism",
    "office",
    "healthcare",
)

CATEGORY_GROUPS = {
    "restaurant": "餐饮服务",
    "cafe": "餐饮服务",
    "fast_food": "餐饮服务",
    "food_court": "餐饮服务",
    "bar": "夜间消费",
    "pub": "夜间消费",
    "school": "教育科研",
    "college": "教育科研",
    "university": "教育科研",
    "kindergarten": "教育科研",
    "library": "教育科研",
    "hospital": "医疗健康",
    "clinic": "医疗健康",
    "doctors": "医疗健康",
    "pharmacy": "医疗健康",
    "bus_stop": "公共交通",
    "subway_entrance": "公共交通",
    "station": "公共交通",
    "platform": "公共交通",
    "parking": "交通出行",
    "fuel": "交通出行",
    "supermarket": "生活消费",
    "mall": "生活消费",
    "convenience": "生活消费",
    "marketplace": "生活消费",
    "bank": "生活服务",
    "atm": "生活服务",
    "post_office": "生活服务",
    "police": "公共服务",
    "fire_station": "公共服务",
    "government": "公共服务",
    "park": "休闲活动",
    "fitness_centre": "休闲活动",
    "sports_centre": "休闲活动",
    "hotel": "住宿出行",
    "residential": "居住空间",
    "apartments": "居住空间",
    "house": "居住空间",
    "dormitory": "居住空间",
    "commercial": "商务办公",
    "retail": "商务消费",
    "industrial": "工业生产",
}

BUILDING_CATEGORY_GROUPS = {
    "apartments": "居住空间",
    "residential": "居住空间",
    "house": "居住空间",
    "dormitory": "居住空间",
    "school": "教育科研",
    "university": "教育科研",
    "hospital": "医疗健康",
    "commercial": "商务办公",
    "retail": "商务消费",
    "office": "商务办公",
    "industrial": "工业生产",
}


def trajectory_bbox(points: list[dict], padding_deg: float = 0.01) -> tuple[float, float, float, float]:
    min_lon = min(point["lon"] for point in points) - padding_deg
    min_lat = min(point["lat"] for point in points) - padding_deg
    max_lon = max(point["lon"] for point in points) + padding_deg
    max_lat = max(point["lat"] for point in points) + padding_deg
    return min_lat, min_lon, max_lat, max_lon


def _cache_path(bbox: tuple[float, float, float, float]):
    settings = get_settings()
    bbox_text = ",".join(f"{item:.4f}" for item in bbox)
    digest = hashlib.sha1(bbox_text.encode("utf-8")).hexdigest()[:16]
    return settings.cache_osm_dir / f"overpass_v4_{digest}.json"


def _overpass_query(bbox: tuple[float, float, float, float]) -> str:
    south, west, north, east = bbox
    blocks = []
    name_keys = (
        "name",
        "name:zh",
        "official_name",
        "official_name:zh",
        "brand",
        "operator",
        "addr:housename",
    )
    for key in name_keys:
        blocks.append(f'nwr["{key}"]({south},{west},{north},{east});')
    for key in TAG_KEYS:
        blocks.append(f'nwr["{key}"]({south},{west},{north},{east});')
    return f"""
[out:json][timeout:25];
(
  {' '.join(dict.fromkeys(blocks))}
);
out center tags;
"""


def _overpass_named_query(bbox: tuple[float, float, float, float]) -> str:
    south, west, north, east = bbox
    return f"""
[out:json][timeout:25];
(
  nwr["name"]({south},{west},{north},{east});
  nwr["name:zh"]({south},{west},{north},{east});
  nwr["official_name"]({south},{west},{north},{east});
  nwr["official_name:zh"]({south},{west},{north},{east});
  nwr["brand"]({south},{west},{north},{east});
  nwr["operator"]({south},{west},{north},{east});
  nwr["addr:housename"]({south},{west},{north},{east});
);
out center tags;
"""


def _overpass_area_geometry_query(bbox: tuple[float, float, float, float]) -> str:
    south, west, north, east = bbox
    return f"""
[out:json][timeout:25];
(
  way["building"]({south},{west},{north},{east});
  way["landuse"]({south},{west},{north},{east});
  way["amenity"]({south},{west},{north},{east});
  way["leisure"]({south},{west},{north},{east});
  way["tourism"]({south},{west},{north},{east});
);
out tags center geom;
"""


def _poi_category(tags: dict[str, Any]) -> str:
    for key in TAG_KEYS:
        if tags.get(key):
            return str(tags[key])
    return "unknown"


def _category_group(tags: dict[str, Any], category: str) -> str:
    if category in CATEGORY_GROUPS:
        return CATEGORY_GROUPS[category]
    building = tags.get("building")
    if building:
        return BUILDING_CATEGORY_GROUPS.get(str(building), "建筑空间")
    landuse = tags.get("landuse")
    if landuse:
        return CATEGORY_GROUPS.get(str(landuse), "土地利用")
    if tags.get("highway") or tags.get("railway") or tags.get("public_transport"):
        return "交通出行"
    if tags.get("office"):
        return "商务办公"
    if tags.get("shop"):
        return "生活消费"
    if tags.get("tourism"):
        return "住宿出行"
    if tags.get("leisure"):
        return "休闲活动"
    if tags.get("healthcare") or tags.get("emergency"):
        return "医疗健康"
    if tags.get("amenity"):
        return "公共设施"
    return "未分类兴趣点"


def _display_name(tags: dict[str, Any], category: str, group: str) -> str:
    for key in (
        "name:zh",
        "name",
        "official_name:zh",
        "official_name",
        "alt_name:zh",
        "alt_name",
        "short_name:zh",
        "short_name",
        "brand:zh",
        "brand",
        "operator:zh",
        "operator",
        "addr:housename",
    ):
        if tags.get(key):
            return str(tags[key])
    if tags.get("building"):
        return f"{group}建筑"
    if tags.get("landuse"):
        return f"{group}区域"
    return category


def _osm_name_fields(tags: dict[str, Any]) -> dict[str, str]:
    keys = (
        "name:zh",
        "name",
        "official_name:zh",
        "official_name",
        "alt_name:zh",
        "alt_name",
        "short_name:zh",
        "short_name",
        "brand:zh",
        "brand",
        "operator:zh",
        "operator",
        "addr:housename",
    )
    return {key: str(tags[key]) for key in keys if tags.get(key)}


def _address_text(tags: dict[str, Any]) -> str | None:
    parts = [
        tags.get("addr:province"),
        tags.get("addr:city"),
        tags.get("addr:district"),
        tags.get("addr:street"),
        tags.get("addr:housenumber"),
        tags.get("addr:place"),
    ]
    text = "".join(str(part) for part in parts if part)
    return text or None


def _element_geometry(element: dict) -> dict | None:
    coords = [
        (float(item["lon"]), float(item["lat"]))
        for item in element.get("geometry", [])
        if item.get("lon") is not None and item.get("lat") is not None
    ]
    if len(coords) < 2:
        return None
    if len(coords) >= 4 and coords[0] == coords[-1]:
        polygon = Polygon(coords)
        if polygon.is_valid and not polygon.is_empty:
            return mapping(polygon)
    line = LineString(coords)
    if line.is_valid and not line.is_empty:
        return mapping(line)
    return None


def _geometry_center(element: dict, geometry_geojson: dict | None) -> tuple[float | None, float | None]:
    lon = element.get("lon") or (element.get("center") or {}).get("lon")
    lat = element.get("lat") or (element.get("center") or {}).get("lat")
    if lon is not None and lat is not None:
        return float(lon), float(lat)
    if geometry_geojson:
        centroid = shape(geometry_geojson).centroid
        return float(centroid.x), float(centroid.y)
    return None, None


def _area_m2(geometry_geojson: dict | None) -> float | None:
    if not geometry_geojson or geometry_geojson.get("type") != "Polygon":
        return None
    try:
        return round(transform(TO_METER, shape(geometry_geojson)).area, 2)
    except Exception:
        return None


def _normalize_overpass_element(element: dict) -> dict | None:
    tags = element.get("tags") or {}
    geometry_geojson = _element_geometry(element)
    lon, lat = _geometry_center(element, geometry_geojson)
    if lon is None or lat is None:
        return None
    category = _poi_category(tags)
    group = _category_group(tags, category)
    geometry_type = geometry_geojson["type"] if geometry_geojson else "Point"
    osm_names = _osm_name_fields(tags)
    return {
        "poi_id": f"{element.get('type', 'osm')}/{element.get('id')}",
        "name": _display_name(tags, category, group),
        "osm_names": osm_names,
        "address": _address_text(tags),
        "category": category,
        "category_group": group,
        "osm_type": element.get("type"),
        "lon": float(lon),
        "lat": float(lat),
        "geometry_type": geometry_type,
        "is_area": geometry_type == "Polygon",
        "area_m2": _area_m2(geometry_geojson),
        "geometry_geojson": geometry_geojson,
        "tags": tags,
    }


async def fetch_osm_pois(points: list[dict]) -> tuple[list[dict], list[str]]:
    warnings: list[str] = []
    if not points:
        return [], warnings

    bbox = trajectory_bbox(points)
    cache_path = _cache_path(bbox)
    if cache_path.exists():
        cached = read_json(cache_path)
        return cached.get("pois", []), cached.get("warnings", [])

    endpoints = (
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass.openstreetmap.ru/api/interpreter",
    )
    queries = (
        ("名称 POI 查询", _overpass_named_query(bbox)),
        ("常用 POI 查询", _overpass_query(bbox)),
        ("建筑面几何查询", _overpass_area_geometry_query(bbox)),
    )
    elements: dict[str, dict] = {}

    async with httpx.AsyncClient(timeout=35) as client:
        for label, query in queries:
            payload = None
            last_error = None
            for endpoint in endpoints:
                try:
                    response = await client.post(
                        endpoint,
                        data={"data": query},
                        headers={"User-Agent": "webgis-profile/0.1"},
                    )
                    response.raise_for_status()
                    payload = response.json()
                    break
                except Exception as exc:
                    last_error = exc
            if payload is None:
                warnings.append(f"{label}失败：{last_error}")
                continue
            for element in payload.get("elements", []):
                element_key = f"{element.get('type', 'osm')}/{element.get('id')}"
                existing = elements.get(element_key, {})
                merged = {**existing, **element}
                if existing.get("tags") or element.get("tags"):
                    merged["tags"] = {**(existing.get("tags") or {}), **(element.get("tags") or {})}
                if existing.get("geometry") and not element.get("geometry"):
                    merged["geometry"] = existing["geometry"]
                elements[element_key] = merged

    pois = []
    for element in elements.values():
        poi = _normalize_overpass_element(element)
        if poi is not None:
            pois.append(poi)

    write_json(cache_path, {"pois": pois, "warnings": warnings})
    return pois, warnings


def _distance_to_poi_m(stay: dict, poi: dict) -> float:
    geometry_geojson = poi.get("geometry_geojson")
    if not geometry_geojson:
        return haversine_m(stay["lon"], stay["lat"], poi["lon"], poi["lat"])
    try:
        stay_point_m = transform(TO_METER, Point(stay["lon"], stay["lat"]))
        poi_geometry_m = transform(TO_METER, shape(geometry_geojson))
        return stay_point_m.distance(poi_geometry_m)
    except Exception:
        return haversine_m(stay["lon"], stay["lat"], poi["lon"], poi["lat"])


def match_stays_with_pois(
    stays: list[dict],
    pois: list[dict],
    radius_m: float = 200,
) -> tuple[list[dict], list[dict]]:
    enriched_stays = [dict(stay) for stay in stays]
    matches: list[dict] = []
    for stay in enriched_stays:
        nearby = []
        for poi in pois:
            distance_m = _distance_to_poi_m(stay, poi)
            if distance_m <= radius_m:
                nearby.append(
                    {
                        "poi_id": poi["poi_id"],
                        "name": poi["name"],
                        "osm_names": poi.get("osm_names", {}),
                        "address": poi.get("address"),
                        "category": poi["category"],
                        "category_group": poi["category_group"],
                        "osm_type": poi.get("osm_type"),
                        "geometry_type": poi.get("geometry_type", "Point"),
                        "is_area": poi.get("is_area", False),
                        "area_m2": poi.get("area_m2"),
                        "distance_m": round(distance_m, 2),
                    }
                )
        nearby = sorted(
            nearby,
            key=lambda item: (
                item["distance_m"],
                0 if item.get("name") and item["name"] != item["category"] else 1,
                0 if item.get("is_area") else 1,
            ),
        )[:8]
        stay["nearby_pois"] = nearby
        stay["poi_categories"] = sorted({item["category"] for item in nearby})
        stay["poi_category_groups"] = sorted({item["category_group"] for item in nearby})
        stay["poi_names"] = sorted(
            {item["name"] for item in nearby if item.get("name") and item["name"] != item["category"]}
        )[:5]
        for item in nearby:
            matches.append(
                {
                    "stay_id": stay["stay_id"],
                    "duration_min": stay["duration_min"],
                    **item,
                }
            )
    return enriched_stays, matches


def match_trajectory_points_with_pois(
    points: list[dict],
    pois: list[dict],
    radius_m: float = 200,
    max_samples: int = 80,
) -> list[dict]:
    if not points or not pois:
        return []

    step = max(1, len(points) // max_samples)
    matches: dict[str, dict] = {}
    for point in points[::step]:
        nearby = []
        for poi in pois:
            distance_m = _distance_to_poi_m(point, poi)
            if distance_m <= radius_m:
                nearby.append((distance_m, poi))

        for distance_m, poi in sorted(nearby, key=lambda item: item[0])[:3]:
            item = matches.setdefault(
                poi["poi_id"],
                {
                    "match_kind": "trajectory_point",
                    "poi_id": poi["poi_id"],
                    "name": poi["name"],
                    "osm_names": poi.get("osm_names", {}),
                    "address": poi.get("address"),
                    "category": poi["category"],
                    "category_group": poi["category_group"],
                    "osm_type": poi.get("osm_type"),
                    "geometry_type": poi.get("geometry_type", "Point"),
                    "is_area": poi.get("is_area", False),
                    "area_m2": poi.get("area_m2"),
                    "distance_m": round(distance_m, 2),
                    "duration_min": 0,
                    "sample_count": 0,
                },
            )
            item["sample_count"] += 1
            item["distance_m"] = min(item["distance_m"], round(distance_m, 2))

    return sorted(
        matches.values(),
        key=lambda item: (-item["sample_count"], item["distance_m"]),
    )[:20]


def poi_geojson(pois: list[dict]) -> dict:
    features = []
    for poi in pois:
        properties = {
            key: value
            for key, value in poi.items()
            if key not in {"lon", "lat", "geometry_geojson", "tags"}
        }
        properties["tags"] = poi.get("tags", {})
        geometry = poi.get("geometry_geojson") or {
            "type": "Point",
            "coordinates": [poi["lon"], poi["lat"]],
        }
        features.append({"type": "Feature", "geometry": geometry, "properties": properties})
    return feature_collection(features)


def summarize_poi_categories(matches: list[dict]) -> list[dict]:
    weighted: Counter[str] = Counter()
    groups: dict[str, str] = {}
    names: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for match in matches:
        if not match.get("duration_min"):
            continue
        weighted[match["category"]] += match.get("duration_min", 0)
        groups[match["category"]] = match.get("category_group", "未分类兴趣点")
        if match.get("name") and match["name"] != match["category"]:
            names[match["category"]][match["name"]] += match.get("duration_min", 0)
    return [
        {
            "category": category,
            "category_group": groups.get(category, "未分类兴趣点"),
            "weighted_duration_min": round(duration, 2),
            "top_names": [name for name, _ in names[category].most_common(5)],
        }
        for category, duration in weighted.most_common(10)
    ]
