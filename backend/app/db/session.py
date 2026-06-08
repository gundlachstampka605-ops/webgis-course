from pathlib import Path
import sqlite3

from app.config import Settings, get_settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    user_id TEXT NOT NULL DEFAULT 'admin',
    user_count INTEGER NOT NULL,
    point_count INTEGER NOT NULL,
    warnings_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analyses (
    analysis_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    user_id TEXT NOT NULL DEFAULT 'admin',
    params_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    profile_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES datasets(dataset_id)
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('user', 'admin')),
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(user_id)
);
"""


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    if column not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def database_path(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    if not settings.database_url.startswith("sqlite:///"):
        raise ValueError("Only sqlite:/// database URLs are supported in this project version.")
    return Path(settings.database_url.removeprefix("sqlite:///"))


def connect(settings: Settings | None = None) -> sqlite3.Connection:
    settings = settings or get_settings()
    db_path = database_path(settings)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(settings: Settings | None = None) -> None:
    with connect(settings) as conn:
        conn.executescript(SCHEMA_SQL)
        _add_column_if_missing(conn, "datasets", "user_id", "TEXT NOT NULL DEFAULT 'admin'")
        _add_column_if_missing(conn, "analyses", "user_id", "TEXT NOT NULL DEFAULT 'admin'")
        conn.execute("UPDATE datasets SET user_id = 'admin' WHERE user_id IS NULL OR user_id = ''")
        conn.execute("UPDATE analyses SET user_id = 'admin' WHERE user_id IS NULL OR user_id = ''")
