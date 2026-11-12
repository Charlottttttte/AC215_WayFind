"""Serve a prebuilt, validated index. Never rebuild silently on Cloud Run."""
import logging
import os

from .api import create_app
from .config import Settings
from .embeddings import make_embedder
from .index import is_current


def create_cloud_app(settings=None):
    settings = settings or Settings.from_env()
    if not is_current(settings, make_embedder(settings.embedder)):
        raise RuntimeError("Packaged index is missing or does not match the dataset/model; rebuild the image")
    return create_app(settings, build_index=False)


def main():
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(create_cloud_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))


if __name__ == "__main__":
    main()
