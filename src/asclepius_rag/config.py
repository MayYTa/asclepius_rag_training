"""Central configuration, loaded from environment variables (and `.env` if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

try:  # python-dotenv is a runtime dependency, but keep config importable without it
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# ASCLEPIUS_DATA_DIR lets a container mount the data elsewhere (default: <repo>/data)
DATA_DIR = Path(os.getenv("ASCLEPIUS_DATA_DIR") or PROJECT_ROOT / "data")
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"


def _env(name: str, default: str) -> str:
    value = os.getenv(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    llm_provider: Literal["ollama", "groq"] = field(
        default_factory=lambda: _env("LLM_PROVIDER", "ollama")  # type: ignore[return-value]
    )

    ollama_host: str = field(default_factory=lambda: _env("OLLAMA_HOST", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: _env("OLLAMA_MODEL", "qwen3.5:9b"))
    ollama_embed_model: str = field(
        default_factory=lambda: _env("OLLAMA_EMBED_MODEL", "bge-m3")
    )

    groq_api_key: str = field(default_factory=lambda: _env("GROQ_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: _env("GROQ_MODEL", "openai/gpt-oss-120b"))

    temperature: float = field(default_factory=lambda: float(_env("LLM_TEMPERATURE", "0.2")))
    # system prompt version (generation/prompt.py); every eval report records it
    prompt_version: str = field(default_factory=lambda: _env("PROMPT_VERSION", "v2"))
    max_tokens: int = field(default_factory=lambda: int(_env("LLM_MAX_TOKENS", "450")))

    chroma_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / _env("CHROMA_DIR", str(DATA_DIR / "chroma"))
    )
    collection_prefix: str = field(default_factory=lambda: _env("COLLECTION_PREFIX", "asclepius"))
    top_k: int = field(default_factory=lambda: int(_env("TOP_K", "5")))
    # weight of the vector ranking in hybrid RRF (BM25 weight = 1.0)
    hybrid_vector_weight: float = field(
        default_factory=lambda: float(_env("HYBRID_VECTOR_WEIGHT", "1.0"))
    )

    # cross-encoder reranking (retrieval mode "rerank"); the model is never auto-downloaded
    reranker_model: str = field(
        default_factory=lambda: _env("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
    )
    rerank_device: str = field(default_factory=lambda: _env("RERANK_DEVICE", "auto"))
    rerank_foods: bool = field(
        default_factory=lambda: _env("RERANK_FOODS", "off").lower() in ("1", "on", "true", "yes")
    )
    retrieval_mode: str = field(default_factory=lambda: _env("RETRIEVAL_MODE", "hybrid"))

    # LLM-as-judge for faithfulness (asclepius-rag judge); empty model = generator's model
    judge_provider: Literal["ollama", "groq"] = field(
        default_factory=lambda: _env("JUDGE_PROVIDER", "ollama")  # type: ignore[return-value]
    )
    judge_model: str = field(default_factory=lambda: _env("JUDGE_MODEL", ""))

    # second safety layer: LLM classifier after the regex guardrails (see guardrails/classifier.py)
    guardrail_llm: bool = field(
        default_factory=lambda: _env("GUARDRAIL_LLM", "on").lower() in ("1", "on", "true", "yes")
    )
    guardrail_model: str = field(  # empty = same as OLLAMA_MODEL
        default_factory=lambda: _env("GUARDRAIL_MODEL", "")
    )
    guardrail_medication_policy: Literal["union", "llm"] = field(
        default_factory=lambda: _env("GUARDRAIL_MEDICATION_POLICY", "llm")  # type: ignore[return-value]
    )

    default_max_meal_volume_ml: int = field(
        default_factory=lambda: int(_env("DEFAULT_MAX_MEAL_VOLUME_ML", "150"))
    )
    default_daily_protein_g: int = field(
        default_factory=lambda: int(_env("DEFAULT_DAILY_PROTEIN_G", "60"))
    )
    default_daily_water_ml: int = field(
        default_factory=lambda: int(_env("DEFAULT_DAILY_WATER_ML", "1800"))
    )

    def __post_init__(self) -> None:
        if self.llm_provider not in ("ollama", "groq"):
            raise ValueError(f"LLM_PROVIDER must be 'ollama' or 'groq', got {self.llm_provider!r}")
        if self.llm_provider == "groq" and not self.groq_api_key:
            raise ValueError("LLM_PROVIDER=groq requires GROQ_API_KEY")
        if self.retrieval_mode not in ("mvp", "bm25", "vector", "hybrid", "rerank"):
            raise ValueError(f"RETRIEVAL_MODE {self.retrieval_mode!r} is not a retrieval mode")
        if self.prompt_version not in ("v1", "v2"):
            raise ValueError(f"PROMPT_VERSION must be v1 or v2, got {self.prompt_version!r}")
        if self.guardrail_medication_policy not in ("union", "llm"):
            raise ValueError("GUARDRAIL_MEDICATION_POLICY must be 'union' or 'llm'")


def get_settings() -> Settings:
    return Settings()
