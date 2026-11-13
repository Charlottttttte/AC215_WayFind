"""Course-template entrypoint: uvicorn api.service:app."""
import logging

from wayfind_retrieval.api import create_app

# Keep structured application events visible with either Uvicorn's CLI or -m.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()

if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
