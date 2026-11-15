set -eu
cp -a /snapshot /tmp/repo
ln -s /tmp/repo/src/frontend-app /frontend-app
cd /tmp/repo/src/api-service
python -m pytest -q > /evidence/api-tests.log 2>&1
cd /tmp/repo
python -m pytest -q src/data-collector/tests src/deployment/tests > /evidence/collector-deployment-tests.log 2>&1
python src/model-training/scripts/audit_labels.py > /evidence/labels-audit.json
cd /tmp/repo/src/model-training
UV_PROJECT_ENVIRONMENT=/tmp/training-venv uv sync --frozen > /evidence/training-sync.log 2>&1
UV_PROJECT_ENVIRONMENT=/tmp/training-venv uv run --frozen pytest -q > /evidence/training-tests.log 2>&1
cd /tmp/repo/src/ml-workflow
UV_PROJECT_ENVIRONMENT=/tmp/workflow-venv uv sync --frozen > /evidence/workflow-sync.log 2>&1
UV_PROJECT_ENVIRONMENT=/tmp/workflow-venv uv run --frozen pytest -q > /evidence/workflow-tests.log 2>&1