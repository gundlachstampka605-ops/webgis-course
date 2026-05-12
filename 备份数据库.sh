#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

DB_PATH="data/webgis_profile.db"

if [[ ! -f "$DB_PATH" ]]; then
  echo "数据库不存在：$DB_PATH"
  exit 1
fi

BACKUP_PATH="data/webgis_profile_$(date +%Y%m%d_%H%M%S).db"
cp "$DB_PATH" "$BACKUP_PATH"

echo "已备份到：$BACKUP_PATH"
