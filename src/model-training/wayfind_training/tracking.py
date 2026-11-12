"""Experiment tracking with Weights & Biases, plus run provenance (git commit).

Mode selection (``WANDB_MODE``):
- ``online``   -- log to wandb.ai (needs ``wandb login`` or ``WANDB_API_KEY``).
- ``offline``  -- the default when no key is available. The run is written under
                  ``<out>/wandb`` and can be uploaded later with ``wandb sync <run dir>``.
- ``disabled`` -- no tracking (unit tests).

On Vertex AI the key is never baked into the image or passed on the command line: set
``WANDB_API_KEY_SECRET=projects/<project>/secrets/<name>/versions/latest`` and the job
reads it from Secret Manager with its own service-account identity.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import urllib.request
from pathlib import Path

log = logging.getLogger("wayfind.training")

METADATA_TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"


def fetch_secret(resource: str) -> str:
    """Read a Secret Manager secret using the runtime service account (Vertex AI, Cloud Run)."""
    request = urllib.request.Request(METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(request, timeout=10) as response:
        token = json.load(response)["access_token"]
    request = urllib.request.Request(
        f"https://secretmanager.googleapis.com/v1/{resource}:access", headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return base64.b64decode(json.load(response)["payload"]["data"]).decode().strip()


def git_commit() -> dict:
    """The code version: baked into the image at build time, else read from the checkout."""
    if os.environ.get("WAYFIND_GIT_COMMIT"):
        return {"commit": os.environ["WAYFIND_GIT_COMMIT"], "dirty": os.environ.get("WAYFIND_GIT_DIRTY") == "1"}
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, check=True)
        return {"commit": commit, "dirty": bool(status.stdout.strip())}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": "unknown", "dirty": None}


def resolve_mode() -> str:
    if os.environ.get("WANDB_API_KEY_SECRET") and not os.environ.get("WANDB_API_KEY"):
        try:
            os.environ["WANDB_API_KEY"] = fetch_secret(os.environ["WANDB_API_KEY_SECRET"])
        except Exception as error:  # noqa: BLE001 -- tracking must not hide the training result
            log.warning("Could not read W&B key from Secret Manager (%s); logging offline", error)
    if os.environ.get("WANDB_MODE"):
        return os.environ["WANDB_MODE"]
    return "online" if os.environ.get("WANDB_API_KEY") else "offline"


class Tracker:
    """Thin wrapper so training code never imports wandb directly or breaks without it."""

    def __init__(self, out_dir: Path, config: dict, job_type: str, name: str | None = None) -> None:
        self.mode = resolve_mode()
        self.run = None
        if self.mode == "disabled":
            return
        import wandb

        (out_dir / "wandb").parent.mkdir(parents=True, exist_ok=True)
        self._wandb = wandb
        self.run = wandb.init(
            project=os.environ.get("WANDB_PROJECT", "wayfind-ranker"),
            entity=os.environ.get("WANDB_ENTITY") or None,
            group=os.environ.get("WANDB_RUN_GROUP") or None,
            job_type=job_type,
            name=name,
            config=config,
            dir=str(out_dir),
            mode=self.mode,
        )

    def log(self, metrics: dict) -> None:
        if self.run:
            self.run.log(metrics)

    def summary(self, metrics: dict) -> None:
        if self.run:
            self.run.summary.update(metrics)

    def table(self, name: str, rows: list[dict]) -> None:
        if self.run and rows:
            columns = list(rows[0])
            self.run.log({name: self._wandb.Table(columns=columns, data=[[row[c] for c in columns] for row in rows])})

    def artifact(self, name: str, kind: str, files: list[Path], metadata: dict) -> None:
        if self.run:
            artifact = self._wandb.Artifact(name, type=kind, metadata=metadata)
            for path in files:
                artifact.add_file(str(path))
            self.run.log_artifact(artifact)

    def finish(self) -> dict:
        if not self.run:
            return {"mode": self.mode}
        info = {
            "mode": self.mode,
            "project": self.run.project,
            "entity": self.run.entity,
            "run_id": self.run.id,
            "run_name": self.run.name,
            "url": self.run.url if self.mode == "online" else None,
            "local_dir": str(Path(self.run.dir).parent),
        }
        self.run.finish()
        return info
