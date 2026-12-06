"""Text embeddings through a local Ollama server."""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence

import ollama

# Several embedding models were trained with task prefixes and lose quality without them.
# (document_prefix, query_prefix) by model family; unknown models get no prefix.
_PREFIXES: dict[str, tuple[str, str]] = {
    "nomic-embed-text": ("search_document: ", "search_query: "),
    "embeddinggemma": ("title: none | text: ", "task: search result | query: "),
    "mxbai-embed-large": ("", "Represent this sentence for searching relevant passages: "),
}


def _prefixes(model: str) -> tuple[str, str]:
    family = model.split(":")[0]
    return _PREFIXES.get(family, ("", ""))


def _batches(items: Sequence[str], size: int) -> Iterator[Sequence[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


class OllamaEmbedder:
    def __init__(self, model: str, host: str, batch_size: int = 64) -> None:
        self.model = model
        self.batch_size = batch_size
        self.client = ollama.Client(host=host)
        self.doc_prefix, self.query_prefix = _prefixes(model)

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for batch in _batches(list(texts), self.batch_size):
            vectors.extend(self._embed_batch(list(batch)))
        return vectors

    def _embed_batch(self, batch: list[str], attempts: int = 2) -> list[list[float]]:
        # Under VRAM pressure (models being swapped) Ollama can answer with an empty list;
        # retry once, then fail loudly instead of an IndexError further down.
        for attempt in range(attempts):
            response = self.client.embed(model=self.model, input=batch, truncate=True)
            if len(response.embeddings) == len(batch):
                return [list(v) for v in response.embeddings]
            if attempt + 1 < attempts:
                time.sleep(0.5)
        raise RuntimeError(f"Ollama returned {len(response.embeddings)} embeddings for "
                           f"{len(batch)} inputs (model {self.model!r})")

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([self.doc_prefix + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.query_prefix + text])[0]

    def check_available(self) -> None:
        """Fail early with an actionable message if Ollama or the model is missing."""
        try:
            installed = {m.model for m in self.client.list().models}
        except Exception as exc:  # connection refused, etc.
            raise RuntimeError(f"Cannot reach Ollama ({exc}). Is `ollama serve` running?") from exc
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        if wanted not in installed:
            raise RuntimeError(f"Embedding model {self.model!r} not found. Run: ollama pull {self.model}")
