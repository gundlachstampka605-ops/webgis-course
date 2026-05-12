#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
NODE_DIR="$ROOT_DIR/.tools/node-v22.22.2-linux-x64"

export PATH="$NODE_DIR/bin:$PATH"

echo "Node: $(node --version)"
echo "npm: $(npm --version)"
echo "当前终端已临时启用项目内 Node 环境。"
echo "示例：cd 前端Vue版 && npm install && npm run dev"

exec "${SHELL:-/bin/bash}"
