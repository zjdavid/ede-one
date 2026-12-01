#!/usr/bin/env bash
set -euo pipefail

# 用法: VPS_HOST=user@your-vps-ip ./deploy/deploy.sh
VPS_HOST="${VPS_HOST:?请先设置 VPS_HOST，例如 VPS_HOST=root@1.2.3.4}"
REMOTE_DIR="${REMOTE_DIR:-/var/www/ede.one}"

echo "1/2 构建静态产物..."
python3 scripts/build.py

echo "2/2 同步 dist/ 到 ${VPS_HOST}:${REMOTE_DIR} ..."
ssh "${VPS_HOST}" "mkdir -p '${REMOTE_DIR}'"
rsync -avz --delete dist/ "${VPS_HOST}:${REMOTE_DIR}/"

echo "✓ 部署完成：https://ede.one"
