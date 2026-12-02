# Build from the repository root. No local volumes or separately running indexer.
FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM python:3.12.12-slim
COPY --from=uv /uv /uvx /bin/
RUN useradd --uid 10001 --create-home app && mkdir /index /data && chown 10001:10001 /index /data
WORKDIR /app
COPY src/api-service/pyproject.toml src/api-service/uv.lock ./
RUN uv sync --frozen --no-dev
COPY src/api-service/wayfind_retrieval ./wayfind_retrieval
COPY src/model-deploy/artifacts/ranker.json /models/ranker.json
COPY src/data-collector/scripts/prepare_snapshot.py /tmp/prepare_snapshot.py
COPY data/ms4-course-dataset/catalog.csv /tmp/catalog.csv
ENV HOME=/home/app HOST=0.0.0.0 PORT=8080 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    WAYFIND_DATA_PATH=/data/catalog.csv WAYFIND_INDEX_DIR=/index WAYFIND_EMBEDDER=minilm \
    WAYFIND_RANKER_PATH=/models/ranker.json WAYFIND_RANKER_REQUIRED=true WAYFIND_RERANK_CANDIDATES=20 \
    OMP_NUM_THREADS=1
USER 10001:10001
RUN /app/.venv/bin/python /tmp/prepare_snapshot.py --source /tmp/catalog.csv --out-dir /data --output-name catalog.csv
# The existing MiniLM implementation verifies its downloaded model. Model cache and
# the resulting index remain in this same image; no model download at startup.
RUN /app/.venv/bin/python -m wayfind_retrieval.index
RUN /app/.venv/bin/python -c "from wayfind_retrieval.cloud import create_cloud_app; from wayfind_retrieval.config import Settings; from wayfind_retrieval.embeddings import make_embedder; from wayfind_retrieval.search import Retriever; from wayfind_retrieval.serving_ranker import load_serving_ranker; s=Settings.from_env(); create_cloud_app(s); load_serving_ranker(s.ranker_path, Retriever(s.index_dir, make_embedder(s.embedder), s.min_score), candidates=s.rerank_candidates)"
EXPOSE 8080
CMD ["/app/.venv/bin/python", "-m", "wayfind_retrieval.cloud"]
