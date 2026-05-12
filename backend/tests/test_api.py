import json

import httpx
import pytest
import pytest_asyncio

from app.main import app


@pytest_asyncio.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


def sample_geojson() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [116.397, 39.908]},
                "properties": {"user_id": "U001", "timestamp": "2026-04-20T08:00:00+08:00"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [116.3971, 39.9081]},
                "properties": {"user_id": "U001", "timestamp": "2026-04-20T08:10:00+08:00"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [116.3972, 39.9082]},
                "properties": {"user_id": "U001", "timestamp": "2026-04-20T08:25:00+08:00"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [116.41, 39.915]},
                "properties": {"user_id": "U001", "timestamp": "2026-04-20T09:00:00+08:00"},
            },
        ],
    }


def phone_geojson() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "time": "2026-05-05T13:09:46.618Z",
                    "provider": "gps",
                    "time_long": 1777986586618,
                    "accuracy": 6.4586926,
                    "altitude": 25.5048828125,
                    "bearing": 286.9,
                    "speed": 0.4,
                },
                "geometry": {"type": "Point", "coordinates": [114.32797799, 30.50822582]},
            },
            {
                "type": "Feature",
                "properties": {
                    "time": "2026-05-05T13:10:07.460Z",
                    "provider": "gps",
                    "time_long": 1777986607460,
                    "accuracy": 7.740233,
                    "altitude": 5.622344970703125,
                    "speed": 0.0,
                },
                "geometry": {"type": "Point", "coordinates": [114.32793586, 30.50813479]},
            },
        ],
    }


@pytest.mark.asyncio
async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_upload_and_analyze_geojson(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/upload/geojson",
        files={"file": ("track.geojson", json.dumps(sample_geojson()), "application/json")},
    )
    assert response.status_code == 200
    dataset_id = response.json()["dataset_id"]
    assert response.json()["point_count"] == 4

    analysis = await client.post(
        f"/api/analyze/{dataset_id}",
        json={"stay_distance_m": 200, "stay_time_min": 20, "cluster_min_samples": 1},
    )
    assert analysis.status_code == 200
    analysis_id = analysis.json()["analysis_id"]
    assert analysis.json()["summary"]["stay_point_count"] >= 1

    profile = await client.get(f"/api/profile/{analysis_id}")
    assert profile.status_code == 200
    assert "metrics" in profile.json()

    datasets = await client.get("/api/upload/datasets")
    assert datasets.status_code == 200
    assert any(item["dataset_id"] == dataset_id for item in datasets.json()["datasets"])

    report = await client.post(f"/api/profile/{analysis_id}/report")
    assert report.status_code == 200
    assert "总体画像" in report.json()["report_text"]

    chat = await client.post(
        f"/api/chat/{analysis_id}",
        json={"question": "这个用户的出行规律怎么样？"},
    )
    assert chat.status_code == 200
    assert chat.json()["answer"]

    exported = await client.get(f"/api/export/{analysis_id}")
    assert exported.status_code == 200
    assert exported.headers["content-type"] == "application/zip"


@pytest.mark.asyncio
async def test_upload_phone_geojson_with_time_field(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/upload/geojson",
        files={"file": ("phone.geojson", json.dumps(phone_geojson()), "application/json")},
    )
    assert response.status_code == 200
    assert response.json()["point_count"] == 2
    assert response.json()["warnings"] == []


@pytest.mark.asyncio
async def test_reject_reversed_coordinate(client: httpx.AsyncClient) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [39.908, 116.397]},
                "properties": {"timestamp": "2026-04-20T08:00:00+08:00"},
            }
        ],
    }
    response = await client.post(
        "/api/upload/geojson",
        files={"file": ("bad.geojson", json.dumps(payload), "application/json")},
    )
    assert response.status_code == 400
