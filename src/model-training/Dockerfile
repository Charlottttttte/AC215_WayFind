# Reranker training/evaluation image. Build from the repository root:
#   docker build -f src/model-training/Dockerfile -t wayfind-training .
# The same image serves as the Vertex AI custom-job container and as the pipeline's
# train/evaluate component (override the entrypoint module for evaluation).
FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM python:3.12.12-slim
COPY --from=uv /uv /uvx /bin/
WORKDIR /app
COPY src/model-training/pyproject.toml src/model-training/uv.lock ./
RUN uv sync --frozen --no-dev
# Shared feature/serving code comes from the API service so training and serving cannot drift.
COPY src/api-service/wayfind_retrieval ./wayfind_retrieval
COPY src/model-training/wayfind_training ./wayfind_training
ARG GIT_COMMIT=unknown
ARG GIT_DIRTY=0
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 \
    WAYFIND_EMBEDDER=minilm WAYFIND_GIT_COMMIT=${GIT_COMMIT} WAYFIND_GIT_DIRTY=${GIT_DIRTY}
# Runs as root on purpose: Vertex AI mounts Cloud Storage at /gcs via FUSE, and the job
# is an ephemeral batch container with no network listener.
# Bake the frozen MiniLM model into the image so the job never downloads it at run time.
RUN /app/.venv/bin/python -c "from wayfind_retrieval.embeddings import MiniLMEmbedder; MiniLMEmbedder().embed(['warm up'])"
ENTRYPOINT ["/app/.venv/bin/python", "-m"]
CMD ["wayfind_training.train", "--help"]
