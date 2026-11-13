# Build from src/: docker build -f data-processor/Dockerfile .
# One dependency lock and retrieval implementation serve both indexing and API.
FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM python:3.12.12-slim
COPY --from=uv /uv /uvx /bin/
RUN useradd --uid 10001 --create-home app && mkdir /index && chown 10001:10001 /index
WORKDIR /app
COPY api-service/pyproject.toml api-service/uv.lock ./
RUN uv sync --frozen --no-dev
COPY api-service/wayfind_retrieval ./wayfind_retrieval
COPY data-processor/cli.py data-processor/docker-entrypoint.sh ./
ENV HOME=/home/app PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    WAYFIND_DATA_PATH=/data/scraped_sheet1.csv WAYFIND_INDEX_DIR=/index
USER 10001:10001
RUN python -c "from wayfind_retrieval.embeddings import MiniLMEmbedder; MiniLMEmbedder().embed(['warm up'])"
ENTRYPOINT ["/bin/sh", "docker-entrypoint.sh"]
CMD ["python", "cli.py"]
