FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM python:3.12.12-slim
COPY --from=uv /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && mkdir /data && chown 10001:10001 /data
COPY scripts ./scripts
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["/app/.venv/bin/python", "scripts/prepare_snapshot.py", "--source", "/input/ms4-course-dataset/catalog.csv", "--out-dir", "/data", "--output-name", "catalog.csv"]
