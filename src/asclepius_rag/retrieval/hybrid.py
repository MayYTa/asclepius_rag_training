"""Retriever over both collections, with four interchangeable strategies.

* ``mvp``     – the original MVP term-hit scorer (guidelines only; the MVP had no food table)
* ``bm25``    – Okapi BM25 with Spanish stemming
* ``vector``  – dense retrieval (Ollama embeddings + ChromaDB, cosine)
* ``hybrid``  – BM25 and vector rankings fused with Reciprocal Rank Fusion (RRF)

RRF (Cormack et al., 2009) merges rankings without having to calibrate their raw scores:
``score(d) = Σ 1 / (k + rank_i(d))`` over each ranking ``i`` that contains ``d``. Exact
matches (dish names, "OS-MRS") come from BM25; paraphrases come from the vectors.

Food records are only added when the question names something in the CENAN table, so
general questions are not padded with random nutrient rows.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from asclepius_rag.config import Settings
from asclepius_rag.embeddings import OllamaEmbedder
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.ingest.pipeline import read_chunks
from asclepius_rag.retrieval.lexical import BM25Index, MVPLexicalScorer, ScoredIds
from asclepius_rag.retrieval.text import tokenize
from asclepius_rag.vectorstore import FOODS, GUIDELINES, VectorStore

Mode = Literal["mvp", "bm25", "vector", "hybrid"]
MODES: tuple[Mode, ...] = ("mvp", "bm25", "vector", "hybrid")

def fold_plural(token: str) -> str:
    """Light plural folding for exact food-name matching (stems collide: manga→mango)."""
    if len(token) > 5 and token.endswith("es"):
        return token[:-2]
    if len(token) > 4 and token.endswith("s"):
        return token[:-1]
    return token


def word_set(text: str) -> set[str]:
    return {fold_plural(t) for t in tokenize(text, stem=False)}


# Words that occur in food names but say nothing about *which* food is meant.
GENERIC_FOOD_WORDS = word_set(
    """agua sal aceite cocido crudo fresco entero polvo natural envasado sancochado frito
    preparado preparacion comida plato porcion proteina fruta verdura carne bebida dulce
    casero alimento calcio hierro vitamina mineral fortificado enriquecido light"""
)


@dataclass
class Retrieved:
    chunk: Chunk
    score: float
    rank: int


@dataclass
class RetrievalResult:
    query: str
    mode: str
    guidelines: list[Retrieved] = field(default_factory=list)
    foods: list[Retrieved] = field(default_factory=list)

    @property
    def all(self) -> list[Retrieved]:
        return self.guidelines + self.foods


def rrf(rankings: Sequence[ScoredIds], k: int = 60,
        weights: Sequence[float] | None = None) -> ScoredIds:
    """(Weighted) Reciprocal Rank Fusion: Σ_i w_i / (k + rank_i(d))."""
    weights = weights or [1.0] * len(rankings)
    fused: dict[str, float] = {}
    for ranking, w in zip(rankings, weights, strict=True):
        for rank, (doc_id, _) in enumerate(ranking, start=1):
            fused[doc_id] = fused.get(doc_id, 0.0) + w / (k + rank)
    return sorted(fused.items(), key=lambda x: x[1], reverse=True)


def _food_name(chunk: Chunk) -> str:
    return re.split(r" \((?:código|grupo)", chunk.text, maxsplit=1)[0]


class Retriever:
    def __init__(self, settings: Settings, chunks: Sequence[Chunk] | None = None,
                 embedder: OllamaEmbedder | None = None, store: VectorStore | None = None,
                 candidates: int = 20, vector_weight: float | None = None) -> None:
        self.settings = settings
        self.vector_weight = (settings.hybrid_vector_weight if vector_weight is None
                              else vector_weight)
        chunks = list(chunks) if chunks is not None else read_chunks()
        self.by_id = {c.id: c for c in chunks}
        self.pools = {
            GUIDELINES: [c for c in chunks if c.kind in ("guideline", "curated")],
            FOODS: [c for c in chunks if c.kind == "food"],
        }
        # Foods are matched on their *name* only: every record shares the same nutrient
        # vocabulary, and a short exact name ("Cebiche de pescado") should beat longer
        # variants ("Cebiche de pescado con chicharrón de pota").
        food_names = [replace(c, heading="", text=_food_name(c)) for c in self.pools[FOODS]]
        self.bm25 = {GUIDELINES: BM25Index(self.pools[GUIDELINES]),
                     FOODS: BM25Index(food_names, b=0.9)}
        self.mvp = MVPLexicalScorer(self.pools[GUIDELINES])
        self.food_vocab = set().union(*(word_set(c.text) for c in food_names))
        self._embedder = embedder
        self._store = store
        self.candidates = candidates

    # lazily created so lexical-only use (tests, eval of bm25/mvp) needs no Ollama/Chroma
    @property
    def embedder(self) -> OllamaEmbedder:
        if self._embedder is None:
            self._embedder = OllamaEmbedder(self.settings.ollama_embed_model,
                                            self.settings.ollama_host)
        return self._embedder

    @property
    def store(self) -> VectorStore:
        if self._store is None:
            self._store = VectorStore(self.settings.chroma_dir, self.settings.collection_prefix)
        return self._store

    def mentions_food(self, query: str) -> bool:
        return bool((word_set(query) & self.food_vocab) - GENERIC_FOOD_WORDS)

    def _vector(self, kind: str, query_vec: list[float], n: int) -> ScoredIds:
        return [(h.id, h.similarity) for h in self.store.query(kind, query_vec, n)]

    def _rank(self, kind: str, query: str, mode: Mode, n: int,
              query_vec: list[float] | None) -> ScoredIds:
        if mode == "mvp":
            return self.mvp.search(query, n) if kind == GUIDELINES else []
        if mode == "bm25":
            return self.bm25[kind].search(query, n)
        assert query_vec is not None
        if mode == "vector":
            return self._vector(kind, query_vec, n)
        lexical = self.bm25[kind].search(query, self.candidates)
        dense = self._vector(kind, query_vec, self.candidates)
        return rrf([lexical, dense], weights=[1.0, self.vector_weight])[:n]

    def retrieve(self, query: str, mode: Mode = "hybrid", k: int | None = None,
                 k_foods: int = 3, include_foods: bool | None = None) -> RetrievalResult:
        if mode not in MODES:
            raise ValueError(f"unknown retrieval mode {mode!r}; choose from {MODES}")
        k = k or self.settings.top_k
        if include_foods is None:
            include_foods = self.mentions_food(query)
        query_vec = self.embedder.embed_query(query) if mode in ("vector", "hybrid") else None

        result = RetrievalResult(query, mode)
        result.guidelines = self._wrap(self._rank(GUIDELINES, query, mode, k, query_vec))
        if include_foods and k_foods > 0:
            result.foods = self._wrap(self._rank(FOODS, query, mode, k_foods, query_vec))
        return result

    def _wrap(self, ranking: ScoredIds) -> list[Retrieved]:
        return [Retrieved(self.by_id[i], s, r) for r, (i, s) in enumerate(ranking, 1)
                if i in self.by_id]
