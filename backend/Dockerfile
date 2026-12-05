FROM python:3.11-slim

WORKDIR /app

# 锁文件必须在 Linux / CI 环境用 pip-compile 生成；勿在 Windows 本地生成后提交，
# 否则会锁入 pywin32 等 sys_platform=='win32' 专属依赖，导致镜像构建失败。
COPY requirements-lock.txt ./
COPY pyproject.toml ./
COPY src ./src

# 先升级打包工具链，避免基础镜像自带的旧 pip/setuptools 带入已知 CVE。
RUN pip install --no-cache-dir --upgrade pip setuptools

# 先按锁定树装齐依赖，再以 --no-deps 装入项目自身（依赖不再重复解析）。
RUN pip install --no-cache-dir -r requirements-lock.txt \
    && pip install --no-cache-dir -e . --no-deps

EXPOSE 8080

CMD ["uvicorn", "slm_mcp_flow.main:app", "--host", "0.0.0.0", "--port", "8080"]
