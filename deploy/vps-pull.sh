#!/usr/bin/env bash
set -euo pipefail

# 在 VPS 上执行的拉取更新脚本（首次请先 git clone 到 /var/www/ede.one-repo）
REPO_DIR="${REPO_DIR:-/var/www/ede.one-repo}"
WEB_ROOT="${WEB_ROOT:-/var/www/ede.one}"

git -C "${REPO_DIR}" pull --ff-only
mkdir -p "${WEB_ROOT}"
rsync -a --delete "${REPO_DIR}/dist/" "${WEB_ROOT}/"

echo "✓ 已更新 ${WEB_ROOT} -> https://ede.one"
