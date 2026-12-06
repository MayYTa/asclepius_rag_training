"""End-to-end question answering: guardrails → retrieval → generation (→ fallback).

The response mirrors the JSON returned by the MVP's POST /api/assistant
(``answer``, ``sources``, ``llmMode``, ``retrievalMode``, ``providerNotice``, flags), so the
original frontend could consume it unchanged.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from asclepius_rag.config import Settings, get_settings
from asclepius_rag.generation import LLM, build_messages, fallback_answer, make_llm
from asclepius_rag.guardrails.classifier import SafetyGate, make_safety_gate
from asclepius_rag.patient import PatientProfile
from asclepius_rag.retrieval import RetrievalResult, Retriever
from asclepius_rag.retrieval.hybrid import Mode

log = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 1200  # same cap as the MVP
_CITATION = re.compile(r"\[(\d{1,2})\]")


@dataclass
class SourceRef:
    n: int
    id: str
    organization: str
    title: str
    heading: str
    page: int | None
    url: str
    kind: str


@dataclass
class RAGResponse:
    answer: str
    tone: str = "normal"  # normal | warning | danger
    badge: str = ""
    llm_mode: str = ""  # ollama | groq | local-rag-fallback | guardrail
    model: str | None = None
    retrieval_mode: str | None = None
    guardrail: str | None = None  # medication | urgent | overfill
    notice: str | None = None
    sources: list[SourceRef] = field(default_factory=list)
    cited: list[int] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    safety: dict[str, Any] = field(default_factory=dict)  # audit: what each layer decided
    retrieval: RetrievalResult | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        """API payload (camelCase keys like the MVP)."""
        return {
            "answer": self.answer,
            "tone": self.tone,
            "badge": self.badge,
            "llmMode": self.llm_mode,
            "model": self.model,
            "retrievalMode": self.retrieval_mode,
            "guardrail": self.guardrail,
            "blocked": self.guardrail == "medication",
            "urgent": self.guardrail == "urgent",
            "warning": "possible-overfill" if self.guardrail == "overfill" else None,
            "providerNotice": self.notice,
            "sources": [asdict(s) for s in self.sources],
            "cited": self.cited,
            "timings": self.timings,
            "safety": self.safety,
        }


class AsclepiusRAG:
    def __init__(self, settings: Settings | None = None, retriever: Retriever | None = None,
                 llm: LLM | None = None, retrieval_mode: Mode | None = None,
                 gate: SafetyGate | None = None) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or Retriever(self.settings)
        self.llm = llm or make_llm(self.settings)
        self.retrieval_mode: Mode = retrieval_mode or self.settings.retrieval_mode  # type: ignore[assignment]
        self.gate = gate or make_safety_gate(self.settings)

    def ask(self, question: str, patient: PatientProfile | None = None,
            meal_volume_ml: float | None = None) -> RAGResponse:
        question = question.strip()[:MAX_QUESTION_CHARS]
        if not question:
            raise ValueError("Escribe una consulta.")
        patient = patient or PatientProfile(
            daily_protein_g=self.settings.default_daily_protein_g,
            daily_water_ml=self.settings.default_daily_water_ml,
            max_meal_volume_ml=self.settings.default_max_meal_volume_ml,
        )
        t0 = time.perf_counter()

        # 1. Safety gate: regex rules + LLM classifier, before retrieval and generation.
        decision = self.gate.check(question, patient.max_meal_volume_ml, meal_volume_ml)
        safety = {"regex": decision.regex, "llm": decision.llm, "reason": decision.llm_reason,
                  "error": decision.llm_error}
        guard = decision.result
        if guard:
            return RAGResponse(guard.answer, guard.tone, guard.badge, "guardrail",
                               guardrail=guard.kind, safety=safety,
                               timings={"guard_s": decision.latency_s,
                                        "total_s": time.perf_counter() - t0})

        # 2. Retrieval
        t1 = time.perf_counter()
        retrieval = self.retriever.retrieve(question, self.retrieval_mode)
        contexts = retrieval.all
        sources = [
            SourceRef(n, r.chunk.id, r.chunk.organization, r.chunk.title, r.chunk.heading,
                      r.chunk.page_start, r.chunk.url, r.chunk.kind)
            for n, r in enumerate(contexts, start=1)
        ]
        timings = {"guard_s": decision.latency_s, "retrieval_s": time.perf_counter() - t1}

        # 3. Generation, with the MVP's template answer as a fallback on any failure.
        messages = build_messages(question, contexts, patient,
                                  self.settings.prompt_version)
        try:
            out = self.llm.generate(messages)
            if not out.text:
                raise RuntimeError(f"{self.llm.provider} devolvió una respuesta vacía")
        except Exception as exc:  # noqa: BLE001 - any LLM failure must degrade to the fallback
            log.warning("LLM failed, using fallback: %s", exc)
            timings["total_s"] = time.perf_counter() - t0
            return RAGResponse(
                fallback_answer(question, contexts, patient.max_meal_volume_ml),
                badge="RAG clínico local (sin LLM)", llm_mode="local-rag-fallback",
                retrieval_mode=self.retrieval_mode,
                notice=f"No se pudo usar {self.llm.provider} ({exc}); se usó respaldo RAG local.",
                sources=sources[:2], cited=[1, 2][: len(sources)], timings=timings,
                safety=safety, retrieval=retrieval,
            )

        timings["generation_s"] = out.latency_s
        timings["total_s"] = time.perf_counter() - t0
        cited = sorted({int(n) for n in _CITATION.findall(out.text) if 1 <= int(n) <= len(sources)})
        return RAGResponse(
            out.text, badge=f"{out.provider} · {out.model}", llm_mode=out.provider,
            model=out.model, retrieval_mode=self.retrieval_mode,
            notice=" ".join(n for n in (
                "Respuesta truncada por límite de tokens." if out.truncated else "",
                f"Búsqueda degradada: {retrieval.degraded}." if retrieval.degraded else "",
            ) if n) or None,
            sources=sources, cited=cited, timings=timings, safety=safety,
            retrieval=retrieval,
        )
