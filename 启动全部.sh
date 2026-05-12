#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

cleanup() {
  if [[ -n "${BACKEND_PID:-}" ]]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [[ -n "${FRONTEND_PID:-}" ]]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

PYTHONPATH=backend python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

cd 前端页面
python3 -m http.server 5173 --bind 0.0.0.0 &
FRONTEND_PID=$!

echo "后端接口: http://localhost:8000/docs"
echo "前端页面: http://localhost:5173"
echo "按 Ctrl+C 关闭前后端服务"

wait
