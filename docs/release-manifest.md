# 发版清单（Release Manifest）

> 版本 **0.3.0**｜构建日期 2026-12-05｜平台 Linux x86_64（容器化）／Node 18 构建前端
> 一键重建：`scripts/build_release.sh`（产物在 `backend/dist/` 与 `frontend/dist/`，均已被 `.gitignore` 排除）

## 1. 组件版本

| 组件 | 版本 | 说明 |
| ---- | ---- | ---- |
| slm-mcp-flow 后端 | 0.3.0 | PyPI 包名 `slm-mcp-flow-backend`，导入名 `slm_mcp_flow` |
| 前端控制台 | 0.3.0 | `slm-mcp-flow-console` |
| Python 运行时 | 3.11 | 后端镜像基础镜像 `python:3.11-slim` |
| Node 构建环境 | 18（CI 为 22） | 仅构建期使用，不进生产产物 |

## 2. 依赖锁定

| 项 | 值 |
| -- | -- |
| 锁定文件 | `backend/requirements-lock.txt`（82 个包，`pip-compile` 于 Linux/Py3.11 生成） |
| SHA-256 | `bc8d80c78cf15817ad106ac908d464ebb0a3021b4fbf4669f064dc9351b8af6d` |
| 前端锁 | `frontend/package-lock.json`（lockfileVersion 3） |

关键直接依赖：

| 包 | 版本 | 包 | 版本 |
| -- | ---- | -- | ---- |
| fastapi | 0.165.1 | sqlalchemy | 2.1.9 |
| redis | 8.2.0 | mcp | 2.3.0 |
| langgraph | 1.2.25 | qdrant-client | 1.20.0 |
| psycopg2-binary | 2.9.13 | alembic | 1.20.1 |
| pydantic | 2.14.4 | | |

## 3. 产物

| 产物 | 路径 | 用途 |
| ---- | ---- | ---- |
| 后端 wheel | `backend/dist/slm_mcp_flow_backend-0.3.0-py3-none-any.whl` | `pip install` 安装后端 |
| 后端源码包 | `backend/dist/slm_mcp_flow_backend-0.3.0.tar.gz` | 源码审计／从源码构建 |
| 离线依赖仓 | `backend/dist/wheels/`（82 个 wheel，约 64 MB） | 无外网环境安装 |
| 前端静态产物 | `frontend/dist/`（index.html + assets） | 交静态服务器／CDN／反向代理托管 |

## 4. 验证记录（本轮实测）

| 项 | 方式 | 结果 |
| -- | ---- | ---- |
| 后端打包 | `python -m build --wheel --sdist`（py3.11 容器） | 成功，wheel 63K／sdist 51K |
| 离线安装 | `--network none` 容器内 `pip install --no-index --find-links=dist/wheels -r requirements-lock.txt` + 装 wheel | 成功，`import slm_mcp_flow` 通过 |
| 前端构建 | Node 18 容器 `npm ci && npm run build` | 成功，JS 392 KB（gzip 128 KB） |
| 前端测试 | 同容器 `npm test` | 9 passed（3 文件） |
| 后端测试 | 容器内全量 | 77 passed（60 单元 + 17 集成） |

## 5. 离线部署步骤

```bash
# 1. 拷贝 backend/dist/ 与 frontend/dist/ 到目标机
# 2. 安装后端（Python 3.11）
python -m venv /opt/slm-mcp-flow/venv && . /opt/slm-mcp-flow/venv/bin/activate
pip install --no-index --find-links=/path/to/backend/dist/wheels -r requirements-lock.txt
pip install --no-index --no-deps /path/to/backend/dist/slm_mcp_flow_backend-0.3.0-py3-none-any.whl

# 3. 迁移与启动
export DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/slm_mcp_flow
alembic upgrade head          # 在 backend/ 目录（含 alembic.ini）执行
uvicorn slm_mcp_flow.main:app --host 0.0.0.0 --port 8080

# 4. 前端：把 frontend/dist/ 交由 Nginx 等静态服务托管，反代 /api 与 /health 到后端
```

## 6. 版本号一致性

后端 `pyproject.toml`、前端 `package.json`、`CHANGELOG.md` 三处均为 `0.3.0`；发布新版本时三处同步修改并在 `CHANGELOG.md` 记录。