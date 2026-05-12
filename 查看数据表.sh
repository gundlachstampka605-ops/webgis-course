#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

DB_PATH="data/webgis_profile.db"

if [[ ! -f "$DB_PATH" ]]; then
  echo "数据库不存在：$DB_PATH"
  exit 1
fi

python3 - <<'PY'
import sqlite3

conn = sqlite3.connect("data/webgis_profile.db")
cur = conn.cursor()
rows = cur.execute(
    "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall()

for name, sql in rows:
    print(f"\n=== {name} ===")
    print(sql)

conn.close()
PY
