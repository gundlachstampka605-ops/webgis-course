import json
from datetime import datetime, timezone
from typing import Any

from app.db.session import connect


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_dataset(
    dataset_id: str,
    filename: str,
    user_count: int,
    point_count: int,
    warnings: list[str],
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO datasets (
                dataset_id, filename, user_count, point_count, warnings_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                filename,
                user_count,
                point_count,
                json.dumps(warnings, ensure_ascii=False),
                utc_now_iso(),
            ),
        )


def get_dataset(dataset_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM datasets WHERE dataset_id = ?",
            (dataset_id,),
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["warnings"] = json.loads(data.pop("warnings_json"))
    return data


def list_datasets(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT
                d.*,
                (
                    SELECT a.analysis_id
                    FROM analyses a
                    WHERE a.dataset_id = d.dataset_id
                    ORDER BY a.created_at DESC
                    LIMIT 1
                ) AS latest_analysis_id
            FROM datasets d
            ORDER BY d.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    result = []
    for row in rows:
        data = dict(row)
        data["warnings"] = json.loads(data.pop("warnings_json"))
        result.append(data)
    return result


def save_analysis(
    analysis_id: str,
    dataset_id: str,
    params: dict[str, Any],
    summary: dict[str, Any],
    profile: dict[str, Any],
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO analyses (
                analysis_id, dataset_id, params_json, summary_json, profile_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                dataset_id,
                json.dumps(params, ensure_ascii=False),
                json.dumps(summary, ensure_ascii=False),
                json.dumps(profile, ensure_ascii=False),
                utc_now_iso(),
            ),
        )


def get_analysis(analysis_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM analyses WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["params"] = json.loads(data.pop("params_json"))
    data["summary"] = json.loads(data.pop("summary_json"))
    data["profile"] = json.loads(data.pop("profile_json"))
    return data
