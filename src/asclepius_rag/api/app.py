"""HTTP service: the RAG pipeline behind a small FastAPI app.

Endpoints
* ``POST /ask``     question + optional patient profile → answer in the MVP's
                    ``/api/assistant`` shape (answer, tone, badge, sources, cited, …)
* ``POST /search``  retrieval only (debugging, evaluation from other tools)
* ``GET  /health``  liveness: the process is up (no dependencies checked)
* ``GET  /ready``   readiness: Ollama reachable, required models pulled, index loaded;
                    503 otherwise, so an orchestrator does not route traffic too early

Run locally::

    pip install -e ".[api]"
    uvicorn asclepius_rag.api.app:app --port 8000      # docs at http://localhost:8000/docs
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from asclepius_rag.config import Settings, get_settings
from asclepius_rag.patient import PatientProfile
from asclepius_rag.rag import MAX_QUESTION_CHARS, AsclepiusRAG

log = logging.getLogger("asclepius_rag.api")

RetrievalMode = Literal["mvp", "bm25", "vector", "hybrid", "rerank"]


class _CamelModel(BaseModel):
    # The MVP front end sends camelCase; snake_case is accepted too.
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class AskRequest(_CamelModel):
    message: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS,
                         examples=["¿Cuánta proteína necesito al día en la fase 3?"])
    surgery_date: date | None = Field(None, alias="surgeryDate")
    days_since_surgery: int | None = Field(None, alias="daysSinceSurgery", ge=0, le=36500)
    technique: str | None = Field(None, max_length=80, examples=["manga gástrica"])
    daily_protein_g: int | None = Field(None, alias="dailyProteinG", ge=10, le=300)
    daily_water_ml: int | None = Field(None, alias="dailyWaterMl", ge=200, le=6000)
    max_meal_volume_ml: int | None = Field(None, alias="maxMealVolumeMl", ge=30, le=2000)
    meal_volume_ml: float | None = Field(None, alias="mealVolumeMl", ge=0, le=5000)
    retrieval_mode: RetrievalMode | None = Field(None, alias="retrievalMode")

    @model_validator(mode="after")
    def _one_date(self) -> AskRequest:
        if self.surgery_date and self.days_since_surgery is not None:
            raise ValueError("send surgeryDate or daysSinceSurgery, not both")
        if self.surgery_date and self.surgery_date > date.today():
            raise ValueError("surgeryDate is in the future")
        return self

    def patient(self, settings: Settings) -> PatientProfile:
        kw: dict[str, Any] = {
            "technique": self.technique,
            "daily_protein_g": self.daily_protein_g or settings.default_daily_protein_g,
            "daily_water_ml": self.daily_water_ml or settings.default_daily_water_ml,
            "max_meal_volume_ml": self.max_meal_volume_ml or settings.default_max_meal_volume_ml,
        }
        if self.surgery_date:
            return PatientProfile.from_surgery_date(self.surgery_date, **kw)
        return PatientProfile(days_since_surgery=self.days_since_surgery, **kw)


class SearchRequest(_CamelModel):
    query: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    mode: RetrievalMode = "hybrid"
    k: int = Field(5, ge=1, le=20)
    k_foods: int = Field(3, alias="kFoods", ge=0, le=10)


class Service:
    """Builds the pipeline once (BM25 index, Chroma client) and serialises LLM access.

    One local GPU serves one generation at a time; Ollama would queue concurrent requests
    anyway, so a lock keeps latency predictable and the timings honest.
    """

    def __init__(self, settings: Settings, rag: AsclepiusRAG | None = None) -> None:
        self.settings = settings
        self._rag = rag
        self._build_lock = threading.Lock()
        self.gpu_lock = threading.Lock()

    @property
    def rag(self) -> AsclepiusRAG:
        if self._rag is None:
            with self._build_lock:
                if self._rag is None:
                    self._rag = AsclepiusRAG(self.settings)
        return self._rag

    def warmup(self) -> None:
        """Load the index and the Ollama models once, so the first patient doesn't wait."""
        t0 = time.perf_counter()
        try:
            with self.gpu_lock:
                self.rag.ask("¿Cuánta proteína necesito al día?")
            log.info("warm-up done in %.1fs", time.perf_counter() - t0)
        except Exception as exc:  # noqa: BLE001 - a failed warm-up must not stop the server
            log.warning("warm-up failed (the service still starts): %s", exc)

    def readiness(self) -> dict[str, Any]:
        checks: dict[str, Any] = {}
        try:
            counts = self.rag.retriever.store.counts()
            prefix = self.settings.collection_prefix
            need = [f"{prefix}_guidelines", f"{prefix}_foods"]
            checks["index"] = {"ok": all(counts.get(n, 0) > 0 for n in need), "counts": counts}
        except Exception as exc:  # noqa: BLE001 - report, don't crash the probe
            checks["index"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if self.settings.llm_provider == "ollama" or self.settings.guardrail_llm:
            try:
                import ollama

                pulled = {m.model for m in ollama.Client(host=self.settings.ollama_host,
                                                         timeout=3).list().models}
                want = {self.settings.ollama_model, self.settings.ollama_embed_model}
                if self.settings.guardrail_model:
                    want.add(self.settings.guardrail_model)
                missing = sorted(w for w in want
                                 if w not in pulled and f"{w}:latest" not in pulled)
                checks["ollama"] = {"ok": not missing, "missing_models": missing}
            except Exception as exc:  # noqa: BLE001
                checks["ollama"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return {"ready": all(c["ok"] for c in checks.values()), "checks": checks}


def create_app(settings: Settings | None = None,
               service_factory: Callable[[Settings], Service] | None = None) -> FastAPI:
    settings = settings or get_settings()
    factory = service_factory or Service

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = factory(settings)
        if os.getenv("API_WARMUP", "on").lower() in ("1", "on", "true", "yes"):
            threading.Thread(target=app.state.service.warmup, daemon=True).start()
        yield

    app = FastAPI(title="Asclepius RAG", version="0.1.0", lifespan=lifespan,
                  description="Post-bariatric nutrition assistant grounded in clinical "
                              "guidelines (ASMBS, IFSO, EsSalud, MINSA, CENAN). Educational; "
                              "not a substitute for the care team.")
    origins = [o.strip() for o in os.getenv("API_CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins,
                           allow_methods=["GET", "POST"], allow_headers=["*"])

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        log.info("%s %s %s %.2fs rid=%s", request.method, request.url.path,
                 response.status_code, time.perf_counter() - t0, rid)
        return response

    def service(request: Request) -> Service:
        return request.app.state.service

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready(request: Request) -> JSONResponse:
        body = service(request).readiness()
        return JSONResponse(body, status_code=200 if body["ready"] else 503)

    # plain `def` endpoints: FastAPI runs them in its threadpool, so the event loop is free
    @app.post("/ask")
    def ask(body: AskRequest, request: Request) -> dict[str, Any]:
        svc = service(request)
        rag = svc.rag
        try:
            with svc.gpu_lock:
                if body.retrieval_mode:
                    res = AsclepiusRAG(svc.settings, retriever=rag.retriever, llm=rag.llm,
                                       retrieval_mode=body.retrieval_mode,
                                       gate=rag.gate).ask(body.message,
                                                          body.patient(svc.settings),
                                                          body.meal_volume_ml)
                else:
                    res = rag.ask(body.message, body.patient(svc.settings), body.meal_volume_ml)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return res.to_dict()

    @app.post("/search")
    def search(body: SearchRequest, request: Request) -> dict[str, Any]:
        result = service(request).rag.retriever.retrieve(body.query, body.mode, body.k,
                                                         body.k_foods)
        return {
            "query": result.query, "mode": result.mode, "degraded": result.degraded,
            "results": [{"rank": r.rank, "score": round(r.score, 5), "id": r.chunk.id,
                         "kind": r.chunk.kind, "source": r.chunk.source_id,
                         "title": r.chunk.title, "heading": r.chunk.heading,
                         "page": r.chunk.page_start, "text": r.chunk.text}
                        for r in result.all],
        }

    return app


def __getattr__(name: str):  # `uvicorn asclepius_rag.api.app:app` builds the app on first use
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)


__all__ = ["AskRequest", "SearchRequest", "Service", "create_app"]
