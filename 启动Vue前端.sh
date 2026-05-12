#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/前端Vue版"
export PATH="$(pwd)/../.tools/node-v22.22.2-linux-x64/bin:$PATH"
npm run dev
