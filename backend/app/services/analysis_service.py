from __future__ import annotations

from uuid import uuid4

from app.db.repository import get_dataset, save_analysis
from app.schemas.api_models import AnalyzeRequest
from app.services.cluster_service import assign_cluster_roles, cluster_stay_points, clusters_geojson
from app.services.file_store import analysis_dir, dataset_dir, read_json, write_json
from app.services.mongo_store import save_analysis_document
from app.services.poi_service import (
    fetch_osm_pois,
    match_trajectory_points_with_pois,
    match_stays_with_pois,
    poi_geojson,
    summarize_poi_categories,
)
from app.services.profile_service import build_profile
from app.services.staypoint_detector import detect_stay_points, stay_points_geojson
from app.services.trajectory_cleaner import clean_points, tracks_geojson
from app.utils.geo import feature_collection, point_feature


async def run_analysis(dataset_id: str, params: AnalyzeRequest, owner_user_id: str = "admin") -> dict:
    dataset = get_dataset(dataset_id)
    if dataset is None:
        raise FileNotFoundError(f"dataset not found: {dataset_id}")

    points_path = dataset_dir(dataset_id) / "points.json"
    points = read_json(points_path)
    cleaned_points, segments, clean_warnings = clean_points(
        points,
        max_speed_kmh=params.max_speed_kmh,
        max_gap_minutes=params.max_gap_minutes,
    )
    stays = detect_stay_points(
        cleaned_points,
        dist_threshold_m=params.stay_distance_m,
        time_threshold_min=params.stay_time_min,
    )
    clustered_stays, clusters = cluster_stay_points(
        stays,
        eps_m=params.cluster_eps_m,
        min_samples=params.cluster_min_samples,
        routine_min_visits=params.routine_min_visits,
        routine_min_duration_min=params.routine_min_duration_min,
    )
    clusters = assign_cluster_roles(clusters)
    cluster_role_by_id = {cluster["cluster_id"]: cluster["role"] for cluster in clusters}
    for stay in clustered_stays:
        if stay["cluster_id"] in cluster_role_by_id:
            stay["cluster_role"] = cluster_role_by_id[stay["cluster_id"]]

    poi_warnings: list[str] = []
    pois: list[dict] = []
    poi_matches: list[dict] = []
    trajectory_poi_matches: list[dict] = []
    if params.enable_osm_poi:
        pois, poi_warnings = await fetch_osm_pois(cleaned_points)
        clustered_stays, poi_matches = match_stays_with_pois(
            clustered_stays,
            pois,
            radius_m=params.poi_radius_m,
        )
        if not poi_matches:
            trajectory_poi_matches = match_trajectory_points_with_pois(
                cleaned_points,
                pois,
                radius_m=params.poi_radius_m,
            )
    top_poi_categories = summarize_poi_categories(poi_matches)
    context_poi_matches = poi_matches or trajectory_poi_matches

    analysis_id = f"A{uuid4().hex[:12]}"
    out_dir = analysis_dir(dataset_id, analysis_id)
    raw_points_geojson = feature_collection([point_feature(point) for point in points])
    cleaned_points_geojson = feature_collection([point_feature(point) for point in cleaned_points])
    profile = build_profile(
        analysis_id,
        dataset_id,
        cleaned_points,
        clustered_stays,
        clusters,
        top_poi_categories=top_poi_categories,
        poi_matches=context_poi_matches,
    )
    summary = {
        "dataset_id": dataset_id,
        "analysis_id": analysis_id,
        "raw_point_count": len(points),
        "cleaned_point_count": len(cleaned_points),
        "segment_count": len(segments),
        "stay_point_count": len(clustered_stays),
        "cluster_count": len(clusters),
        "routine_area_count": sum(1 for cluster in clusters if cluster.get("is_routine_area")),
        "poi_count": len(pois),
        "poi_match_count": len(poi_matches),
        "trajectory_poi_match_count": len(trajectory_poi_matches),
        "avg_speed_kmh": profile["metrics"].get("avg_speed_kmh", 0),
        "p85_speed_kmh": profile["metrics"].get("p85_speed_kmh", 0),
        "dominant_motion_state": profile.get("motion_state", {}).get("dominant_motion_state"),
        "warnings": clean_warnings + poi_warnings,
    }

    write_json(out_dir / "raw_points.geojson", raw_points_geojson)
    write_json(out_dir / "cleaned_points.geojson", cleaned_points_geojson)
    write_json(out_dir / "cleaned_tracks.geojson", tracks_geojson(segments))
    write_json(out_dir / "stay_points.geojson", stay_points_geojson(clustered_stays))
    write_json(out_dir / "stay_points_with_poi.geojson", stay_points_geojson(clustered_stays))
    write_json(out_dir / "clusters.geojson", clusters_geojson(clusters))
    write_json(
        out_dir / "routine_clusters.geojson",
        clusters_geojson([cluster for cluster in clusters if cluster.get("is_routine_area")]),
    )
    write_json(out_dir / "poi.geojson", poi_geojson(pois))
    write_json(out_dir / "poi_matches.json", poi_matches)
    write_json(out_dir / "trajectory_poi_matches.json", trajectory_poi_matches)
    write_json(out_dir / "profile.json", profile)
    write_json(out_dir / "summary.json", summary)

    save_analysis(
        analysis_id=analysis_id,
        dataset_id=dataset_id,
        params=params.model_dump(),
        summary=summary,
        profile=profile,
        user_id=owner_user_id,
    )
    save_analysis_document(
        analysis_id=analysis_id,
        dataset_id=dataset_id,
        params=params.model_dump(),
        summary=summary,
        profile=profile,
        output_dir=str(out_dir),
        owner_user_id=owner_user_id,
    )
    return {"analysis_id": analysis_id, "dataset_id": dataset_id, "summary": summary}
