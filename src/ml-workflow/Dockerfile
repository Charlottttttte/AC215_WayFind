FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM gcr.io/google.com/cloudsdktool/google-cloud-cli:573.0.0-stable
COPY --from=uv /uv /uvx /usr/local/bin/
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates bash tar && rm -rf /var/lib/apt/lists/*
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_PROJECT_ENVIRONMENT=/opt/workflow-venv
WORKDIR /opt/workflow
COPY pyproject.toml uv.lock ./
RUN uv python install 3.12 && uv sync --frozen --no-dev
ENV PATH="/opt/workflow-venv/bin:$PATH" WAYFIND_WORKFLOW_PYTHON=/opt/workflow-venv/bin/python
COPY pipeline.py compile_only.py run.sh docker-entrypoint.sh ./
RUN sed -i 's/\r$//' /opt/workflow/*.sh && chmod +x /opt/workflow/*.sh
WORKDIR /workspace
ENTRYPOINT ["/bin/bash", "/opt/workflow/docker-entrypoint.sh"]
