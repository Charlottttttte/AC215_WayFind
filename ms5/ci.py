"""Extend the existing MS4 pull request checks without replacing teammates' jobs."""
from pathlib import Path
import re

path = Path(".github/workflows/ms4.yml")
old = path.read_text()
if "pull_request" not in old or "pytest --cov=wayfind_retrieval --cov=api" not in old:
    raise SystemExit("Workflow differs from MS4. Inspect it before editing.")
def threshold(m):
    return "--cov-fail-under=" + str(max(70, int(m.group(1))))
new, n = re.subn(r"--cov-fail-under=(\d+)(?=\s)", threshold, old)
if n != 1:
    raise SystemExit("Expected one backend coverage threshold. No changes written.")
if "  ms5-extra-tests:" not in new:
    new = new.rstrip() + """
  ms5-extra-tests:
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - uses: astral-sh/setup-uv@v6
      - name: Test ML workflow compilation offline
        working-directory: src/ml-workflow
        run: uv run --frozen pytest
      - name: Test deployment checks without cloud credentials
        run: uv run --project src/ml-workflow --frozen python -m pytest -q src/deployment/tests
      - name: Check public and internal service routing
        run: python ms5/test_render.py
"""
path.write_text(new)
print("Updated", path)
