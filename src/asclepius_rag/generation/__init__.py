"""Prompt building, LLM providers (Ollama local, Groq hosted) and the no-LLM fallback."""

from __future__ import annotations

import re
from collections.abc import Sequence

from asclepius_rag.generation.llm import LLM, LLMResponse, make_llm
from asclepius_rag.generation.prompt import SYSTEM_PROMPT, build_messages, format_context
from asclepius_rag.retrieval import Retrieved
from asclepius_rag.retrieval.text import normalize

__all__ = [
    "LLM",
    "SYSTEM_PROMPT",
    "LLMResponse",
    "build_messages",
    "fallback_answer",
    "format_context",
    "make_llm",
]

_LIMA_DISH = re.compile(
    r"(limen|aji|causa|caldo|pure|pescado|pollo|guiso|ceviche|cebiche|quinua|zapallo|papa|"
    r"sudado|almuerzo|cena)"
)


def fallback_answer(question: str, contexts: Sequence[Retrieved], max_meal_volume_ml: int) -> str:
    """Template answer used when no LLM is reachable (port of the MVP's buildLocalRagAnswer)."""
    if _LIMA_DISH.search(normalize(question)):
        intro = (
            "Para preparaciones limeñas en tu etapa actual, prioriza proteínas magras bien "
            "cocidas, texturas suaves sin aderezos pesados ni ají irritante, y respeta un volumen "
            f"máximo de {max_meal_volume_ml} ml por ingesta."
        )
    else:
        intro = (
            "De acuerdo con las guías clínicas cargadas, prioriza proteína de alto valor "
            f"biológico, porciones de hasta {max_meal_volume_ml} ml, masticación lenta y "
            "separación de líquidos por 30 minutos."
        )
    snippets = [
        f"[{n}] {r.chunk.organization}" + (f" ({r.chunk.heading})" if r.chunk.heading else "")
        + f": {r.chunk.text}"
        for n, r in enumerate(contexts[:2], start=1)
    ]
    if not snippets:
        return f"{intro} Recuerda seguir la pauta personalizada de tu nutricionista."
    return f"{intro}\n\nRespaldo clínico:\n" + "\n".join(snippets)
