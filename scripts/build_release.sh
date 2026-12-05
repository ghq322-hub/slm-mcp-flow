#!/usr/bin/env bash
# 构建可复现交付产物：后端 wheel/sdist + 离线依赖仓 + 前端静态产物。
#
# 前置：Docker 可用；本机或 CI 已有 python:3.11-slim 与 node:18-alpine 镜像
#      （CI 直接用官方 tag；离线环境请把镜像标签改成你们内网的镜像地址）。
# 产物：backend/dist/（wheel、sdist、wheels/ 离线仓）、frontend/dist/（静态文件）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY_IMAGE="${PY_IMAGE:-python:3.11-slim}"
NODE_IMAGE="${NODE_IMAGE:-node:18-alpine}"

echo "==> 构建后端 wheel + sdist"
docker run --rm -v "$ROOT/backend:/b" -w /b "$PY_IMAGE" sh -c '
  pip install -q build
  python -m build --wheel --sdist
'

echo "==> 下载锁定依赖 wheel（离线仓）"
docker run --rm -v "$ROOT/backend:/b" -w /b "$PY_IMAGE" sh -c '
  pip download -q -r requirements-lock.txt -d dist/wheels
'

echo "==> 校验：无网络环境安装 wheel + 离线仓"
docker run --rm --network none -v "$ROOT/backend:/b" -w /b "$PY_IMAGE" sh -c '
  pip install -q --no-index --find-links=dist/wheels -r requirements-lock.txt
  pip install -q --no-index --no-deps dist/*.whl
  python -c "import slm_mcp_flow; print(\"offline install OK\")"
'

echo "==> 构建前端静态产物"
docker run --rm -v "$ROOT/frontend:/f" -w /f "$NODE_IMAGE" sh -c '
  npm ci
  npm run build
'

echo "==> 产物清单"
ls -lh "$ROOT/backend/dist" "$ROOT/frontend/dist"