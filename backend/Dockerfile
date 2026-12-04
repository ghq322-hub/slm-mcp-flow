FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

# 生产可改为先 COPY requirements-lock.txt，再 `pip install --no-cache-dir -r requirements-lock.txt`。
# 锁文件必须在 Linux / CI 环境用 pip-compile 生成；勿在 Windows 本地生成后提交，
# 否则会锁入 pywin32 等 sys_platform=='win32' 专属依赖，导致镜像构建失败。
RUN pip install --no-cache-dir .

EXPOSE 8080

CMD ["uvicorn", "slm_mcp_flow.main:app", "--host", "0.0.0.0", "--port", "8080"]
