"""Cross-encoder reranking of retrieval candidates.

A bi-encoder (bge-m3) embeds question and chunk separately; a cross-encoder reads them
together and scores relevance directly, which is slower but more precise. It is used on a
short candidate list: the hybrid top-N (default 20) is re-scored and the best k are kept.

Default model: ``BAAI/bge-reranker-v2-m3`` (multilingual, ~2.3 GB). It is loaded with
``local_files_only=True``: the code never downloads it. To install it::

    hf download BAAI/bge-reranker-v2-m3          # or: huggingface-cli download ...

and the optional dependency: ``pip install -e ".[rerank]"`` (sentence-transformers).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

from asclepius_rag.ingest.models import Chunk

log = logging.getLogger(__name__)


class RerankerUnavailable(RuntimeError):
    pass


class CrossEncoderReranker:
    def __init__(self, model_name: str, device: str = "auto", max_length: int = 512,
                 batch_size: int = 16) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self.batch_size = batch_size
        self._model = None
        self.last_latency_s = 0.0

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RerankerUnavailable(
                'sentence-transformers is not installed: pip install -e ".[rerank]"') from exc
        device = None if self.device == "auto" else self.device
        try:
            self._model = CrossEncoder(self.model_name, device=device,
                                       max_length=self.max_length, local_files_only=True)
        except OSError as exc:
            raise RerankerUnavailable(
                f"reranker model {self.model_name!r} is not downloaded. "
                f"Run: hf download {self.model_name}") from exc
        log.info("loaded reranker %s on %s", self.model_name, self._model.device)
        return self._model

    def score(self, query: str, chunks: Sequence[Chunk]) -> list[float]:
        if not chunks:
            return []
        model = self._load()
        t0 = time.perf_counter()
        pairs = [(query, c.embedding_text()) for c in chunks]
        scores = model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
        self.last_latency_s = time.perf_counter() - t0
        return [float(s) for s in scores]
