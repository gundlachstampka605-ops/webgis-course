#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

DB_PATH="data/webgis_profile.db"
TABLE_NAME="${1:-datasets}"
LIMIT_COUNT="${2:-20}"

if [[ ! -f "$DB_PATH" ]]; then
  echo "数据库不存在：$DB_PATH"
  exit 1
fi

python3 - "$TABLE_NAME" "$LIMIT_COUNT" <<'PY'
import json
import sqlite3
import sys

table_name = sys.argv[1]
limit_count = int(sys.argv[2])

allowed_tables = {"datasets", "analyses"}
if table_name not in allowed_tables:
    print(f"只允许查询这些表：{', '.join(sorted(allowed_tables))}")
    raise SystemExit(1)

conn = sqlite3.connect("data/webgis_profile.db")
conn.row_factory = sqlite3.Row
rows = conn.execute(
    f"SELECT * FROM {table_name} ORDER BY created_at DESC LIMIT ?",
    (limit_count,),
).fetchall()

for row in rows:
    print(json.dumps(dict(row), ensure_ascii=False, indent=2))

if not rows:
    print("没有数据。")

conn.close()
PY
