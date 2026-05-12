#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

DB_PATH="data/webgis_profile.db"

if [[ ! -f "$DB_PATH" ]]; then
  echo "数据库不存在：$DB_PATH"
  exit 0
fi

BACKUP_PATH="data/webgis_profile_before_clear_$(date +%Y%m%d_%H%M%S).db"
cp "$DB_PATH" "$BACKUP_PATH"

python3 - <<'PY'
import sqlite3

conn = sqlite3.connect("data/webgis_profile.db")
cur = conn.cursor()
cur.execute("DELETE FROM analyses")
cur.execute("DELETE FROM datasets")
conn.commit()
conn.close()
PY

echo "已清空 datasets 和 analyses。"
echo "清空前备份：$BACKUP_PATH"
