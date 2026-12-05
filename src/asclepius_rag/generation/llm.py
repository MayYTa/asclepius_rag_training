"""LLM providers: local Ollama (default) and Groq (OpenAI-compatible API, as in the MVP)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx
import ollama

from asclepius_rag.config import Settings

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    latency_s: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    truncated: bool = False


class LLM(Protocol):
    provider: str
    model: str

    def generate(self, messages: list[dict[str, str]]) -> LLMResponse: ...


class OllamaLLM:
    provider = "ollama"

    def __init__(self, model: str, host: str, temperature: float = 0.2, max_tokens: int = 450,
                 num_ctx: int = 8192) -> None:
        self.model = model
        self.client = ollama.Client(host=host)
        self.options = {"temperature": temperature, "num_predict": max_tokens, "num_ctx": num_ctx}

    def generate(self, messages: list[dict[str, str]]) -> LLMResponse:
        t0 = time.perf_counter()
        # think=False: Qwen3-family models otherwise spend the token budget "reasoning".
        r = self.client.chat(model=self.model, messages=messages, options=self.options,
                             think=False)
        text = _THINK.sub("", r.message.content or "").strip()
        return LLMResponse(text, self.model, self.provider, time.perf_counter() - t0,
                           r.prompt_eval_count, r.eval_count, r.done_reason == "length")


class GroqLLM:
    provider = "groq"
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, model: str, api_key: str, temperature: float = 0.2,
                 max_tokens: int = 450, timeout_s: float = 20.0) -> None:
        self.model = model
        self.api_key = api_key
        self.temperature, self.max_tokens, self.timeout_s = temperature, max_tokens, timeout_s

    def generate(self, messages: list[dict[str, str]]) -> LLMResponse:
        t0 = time.perf_counter()
        r = httpx.post(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "messages": messages,
                  "temperature": self.temperature, "max_tokens": self.max_tokens},
            timeout=self.timeout_s,
        )
        r.raise_for_status()
        data = r.json()
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return LLMResponse((choice["message"].get("content") or "").strip(), self.model,
                           self.provider, time.perf_counter() - t0, usage.get("prompt_tokens"),
                           usage.get("completion_tokens"), choice.get("finish_reason") == "length")


def make_llm(settings: Settings) -> LLM:
    if settings.llm_provider == "groq":
        return GroqLLM(settings.groq_model, settings.groq_api_key, settings.temperature,
                       settings.max_tokens)
    return OllamaLLM(settings.ollama_model, settings.ollama_host, settings.temperature,
                     settings.max_tokens)
