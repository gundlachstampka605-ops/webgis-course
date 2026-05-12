#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

DB_PATH="data/webgis_profile.db"

if [[ ! -f "$DB_PATH" ]]; then
  echo "数据库不存在：$DB_PATH"
  echo "先启动后端或上传一次轨迹文件后，SQLite 数据库会自动创建。"
  exit 0
fi

echo "数据库文件：$DB_PATH"
echo "文件大小：$(du -h "$DB_PATH" | awk '{print $1}')"
echo

python3 - <<'PY'
import sqlite3
from pathlib import Path

db_path = Path("data/webgis_profile.db")
conn = sqlite3.connect(db_path)
cur = conn.cursor()

page_count = cur.execute("PRAGMA page_count").fetchone()[0]
page_size = cur.execute("PRAGMA page_size").fetchone()[0]
tables = cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall()

print(f"SQLite 页数：{page_count}")
print(f"每页字节：{page_size}")
print(f"数据库估算大小：{page_count * page_size / 1024:.2f} KB")
print()
print("数据表：")
for (table_name,) in tables:
    count = cur.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    print(f"- {table_name}: {count} 行")

conn.close()
PY
