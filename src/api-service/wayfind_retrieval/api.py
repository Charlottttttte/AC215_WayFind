"""HTTP API: ``POST /search`` and ``GET /health``.

The response shape follows ``src/frontend-app/API_CONTRACT.md``. Queries contain student profile text,
so logs record only query length, result IDs and latency, never the query itself.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import Settings
from .degree import router as degree_router
from .embeddings import make_embedder
from .index import ensure_index
from .reranking import LoadedRanker, RankerLoadError, RankerPredictionError, load_ranker
from .search import Hit, Retriever, collapse_twins
from .serving_ranker import load_serving_ranker

log = logging.getLogger("wayfind.api")


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(max_length=4000, strict=True)
    top_k: int = Field(default=5, ge=1, le=20, strict=True)

    @field_validator("query")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must not be blank")
        return value.strip()


class ApprovalMetadata(BaseModel):
    status: Literal["approved", "not_approved", "unknown"] = "unknown"
    source: str = ""
    date: str = ""
    notes: str = ""
    record_type: Literal["verified", "fixture", "unknown"] = "unknown"


class SyllabusEvidence(BaseModel):
    offering_id: str = ""
    term: str = ""
    status: Literal["available", "local_draft", "unknown"] = "unknown"
    reference: str = ""
    source: str = ""
    notes: str = ""


class CourseResult(BaseModel):
    course_id: str
    canonical_course_id: str
    subject_catalog: str
    school: str
    source_course_id: str
    course_id_type: str
    offering_ids: list[str]
    title: str
    term: str
    description: str
    context: str
    source_urls: list[str]
    retrieved_at: str
    missing_or_uncertain_fields: list[str]
    score: float
    chunk_id: str
    requirement_area: str
    harvard_course_id: str
    ranker_score: float | None = None
    # Other catalog numbers of this same course (cross-listings, undergraduate/graduate
    # numbers). They are merged into this result instead of taking their own slot.
    also_listed_as: list[str] = Field(default_factory=list)
    approval: ApprovalMetadata = Field(default_factory=ApprovalMetadata)
    verified_aliases: list[str] = Field(default_factory=list)
    alias_provenance: list[dict[str, str]] = Field(default_factory=list)
    syllabi: list[SyllabusEvidence] = Field(default_factory=list)
    historical_syllabi: list[dict[str, str]] = Field(default_factory=list)


class SearchResponse(BaseModel):
    dataset_version: str
    embedding_model: str
    ranking_mode: Literal["embedding", "reranked"]
    model_version: str | None = None
    ranker_version: str | None
    ranker_training_data_version: str | None
    ranker_artifact_sha256: str | None
    results: list[CourseResult]


def to_result(hit: Hit, ranker_score: float | None = None, also_listed_as: list[str] | None = None) -> CourseResult:
    course = hit.course
    return CourseResult(
        course_id=course.course_id,
        canonical_course_id=course.canonical_course_id,
        subject_catalog=course.subject_catalog,
        school=course.school,
        source_course_id=course.source_course_id,
        course_id_type=course.course_id_type,
        offering_ids=course.offering_ids,
        title=course.title,
        term="; ".join(course.terms),
        description=course.description,
        context=hit.context,
        source_urls=course.source_urls,
        retrieved_at=course.retrieved_at,
        missing_or_uncertain_fields=course.missing_or_uncertain_fields,
        score=round(hit.score, 4),
        chunk_id=hit.chunk_id,
        requirement_area=course.requirement_area,
        harvard_course_id=course.harvard_course_id,
        ranker_score=ranker_score,
        also_listed_as=also_listed_as or [],
        approval=course.approval,
        verified_aliases=course.verified_aliases,
        alias_provenance=course.alias_provenance,
        syllabi=course.syllabi,
        historical_syllabi=course.historical_syllabi,
    )


def create_app(settings: Settings | None = None, build_index: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Load the model and index once at startup, not per request.
        embedder = make_embedder(settings.embedder)
        if build_index:
            ensure_index(settings, embedder)
        app.state.retriever = Retriever(settings.index_dir, embedder, settings.min_score)
        app.state.ranker = None
        app.state.ranker_error = False
        if settings.ranker_path or settings.ranker_factory or settings.ranker_required:
            try:
                if not settings.ranker_path:
                    raise RankerLoadError("Ranker path must be configured")
                if settings.ranker_factory:
                    # Compatibility with the earlier generic adapter contract.
                    app.state.ranker = load_ranker(
                        settings.ranker_path, settings.ranker_factory,
                        dataset_version=app.state.retriever.dataset_version, embedder=embedder,
                    )
                else:
                    app.state.ranker = load_serving_ranker(
                        settings.ranker_path, app.state.retriever, candidates=settings.rerank_candidates,
                    )
            except Exception as exc:
                app.state.ranker_error = True
                log.error(json.dumps({"event": "ranker_load_failed", "error_type": type(exc).__name__}))
        ranker = app.state.ranker
        log.info(json.dumps({"event": "serving_started", "dataset_version": app.state.retriever.dataset_version,
                             "ranker_status": "unavailable" if app.state.ranker_error else "ready" if ranker else "disabled",
                             "ranker_version": ranker.version if ranker else None,
                             "model_version": ranker.version if ranker else None}))
        yield

    app = FastAPI(title="WayFind course search API", version="0.2.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.include_router(degree_router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # Pydantic's default response echoes input, which may contain a profile.
        detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"code": "INVALID_REQUEST", "detail": detail})

    @app.middleware("http")
    async def correlate_request(request: Request, call_next):
        supplied = request.headers.get("X-Request-ID", "")
        request.state.request_id = supplied if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", supplied) else uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.get("/healthz")
    @app.get("/live", include_in_schema=False)
    def live() -> dict:
        return {"status": "ok", "component": "backend"}

    @app.get("/api/status")
    @app.get("/health", include_in_schema=False)
    def health(request: Request):
        manifest = request.app.state.retriever.manifest
        ranker: LoadedRanker | None = request.app.state.ranker
        failed = request.app.state.ranker_error
        body = {
            "status": "unavailable" if failed else "ok",
            "component": "backend",
            "dataset_version": manifest["dataset_version"],
            "embedding_model": manifest["embedding_model"],
            "courses": manifest["courses"],
            "chunks": manifest["chunks"],
            "ranker_status": "unavailable" if failed else "ready" if ranker else "disabled",
            "ranking_mode": "unavailable" if failed else "reranked" if ranker else "embedding",
            "ranker_version": ranker.version if ranker else None,
            "model_version": ranker.version if ranker else None,
            "ranker_training_data_version": ranker.training_data_version if ranker else None,
            "ranker_artifact_sha256": ranker.artifact_sha256 if ranker else None,
        }
        if failed:
            body["code"] = "RANKER_UNAVAILABLE"
        return JSONResponse(status_code=503 if failed else 200, content=body)

    @app.post("/api/search", response_model=SearchResponse)
    @app.post("/search", response_model=SearchResponse, include_in_schema=False)
    def search(body: SearchRequest, request: Request) -> SearchResponse | JSONResponse:
        retriever: Retriever = request.app.state.retriever
        ranker: LoadedRanker | None = request.app.state.ranker
        started = time.perf_counter()
        fields = {"event": "search", "request_id": request.state.request_id,
                  "dataset_version": retriever.dataset_version,
                  "ranker_version": ranker.version if ranker else None,
                  "model_version": ranker.version if ranker else None,
                  "ranker_artifact_sha256": ranker.artifact_sha256 if ranker else None,
                  "query_chars": len(body.query), "top_k": body.top_k}
        if request.app.state.ranker_error:
            log.warning(json.dumps({**fields, "event": "search_failed", "code": "RANKER_UNAVAILABLE"}))
            return JSONResponse(status_code=503, content={"code": "RANKER_UNAVAILABLE", "error": "Configured ranker is unavailable"})
        try:
            # Retrieve a broader pool than top_k in both modes: the ranker reorders it,
            # and merging cross-listed twins can free slots that the next courses fill.
            hits = retriever.search(body.query, max(body.top_k, settings.rerank_candidates))
        except Exception as exc:
            log.error(json.dumps({**fields, "event": "search_failed", "code": "RETRIEVAL_FAILED", "error_type": type(exc).__name__}))
            return JSONResponse(status_code=503, content={"error": "Search service unavailable"})
        try:
            # Order the whole pool, then merge twins, then cut to top_k.
            ordered = ranker.rerank(body.query, hits, len(hits)) if ranker else [(hit, None) for hit in hits]
            ranked = collapse_twins(ordered, retriever.twins, body.top_k)
        except RankerPredictionError:
            log.error(json.dumps({**fields, "event": "search_failed", "code": "RANKER_PREDICTION_FAILED"}))
            return JSONResponse(status_code=503, content={"code": "RANKER_PREDICTION_FAILED", "error": "Ranker prediction failed"})
        log.info(json.dumps({**fields, "ranking_mode": "reranked" if ranker else "embedding",
                             "candidate_count": len(hits), "results": [h.course.course_id for h, _, _ in ranked],
                             "latency_ms": round((time.perf_counter() - started) * 1000, 2)}))
        return SearchResponse(
            dataset_version=retriever.dataset_version,
            embedding_model=retriever.embedder.name,
            ranking_mode="reranked" if ranker else "embedding",
            model_version=ranker.version if ranker else None,
            ranker_version=ranker.version if ranker else None,
            ranker_training_data_version=ranker.training_data_version if ranker else None,
            ranker_artifact_sha256=ranker.artifact_sha256 if ranker else None,
            results=[to_result(hit, score, also) for hit, score, also in ranked],
        )

    return app


def main() -> None:
    import os

    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(create_app(), host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
