"""Lexical retrievers: the MVP's term-hit scorer (baseline) and Okapi BM25."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

from asclepius_rag.ingest.models import Chunk
from asclepius_rag.retrieval.text import normalize, tokenize

ScoredIds = list[tuple[str, float]]


class MVPLexicalScorer:
    """Faithful port of the MVP ranking (route.ts).

    For each query term (> 3 chars, not a stopword): +2 if it appears in the chunk heading,
    +1 if it appears in the content. Substring matching, no stemming, no length
    normalisation and no term weighting, so frequent words count as much as rare ones.
    """

    STOPWORDS = frozenset([  # verbatim from route.ts
        "para", "como", "cómo", "esta", "este", "esto", "estos", "estas", "sobre",
        "pero", "porque", "cuando", "donde", "quien", "cual", "unos", "unas", "tiene",
        "tengo", "puedo", "quiero", "hacer", "tomar", "comer", "algo", "despues",
        "después", "antes", "entre", "hacia", "desde", "hasta", "muy", "mas", "más",
    ])

    def __init__(self, chunks: Sequence[Chunk]) -> None:
        self.docs = [(c.id, normalize(c.heading or ""), normalize(c.text)) for c in chunks]

    def search(self, query: str, k: int = 5) -> ScoredIds:
        terms = [t for t in re.split(r"[^a-z0-9]+", normalize(query))
                 if len(t) > 3 and t not in self.STOPWORDS]
        scored = []
        for doc_id, heading, content in self.docs:
            score = sum((2 if t in heading else 0) + (1 if t in content else 0) for t in terms)
            scored.append((doc_id, float(score)))
        scored.sort(key=lambda x: x[1], reverse=True)  # stable: ties keep index order
        return scored[:k]


class BM25Index:
    """Okapi BM25 over stemmed tokens of heading + text (headings counted twice)."""

    def __init__(self, chunks: Sequence[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.ids = [c.id for c in chunks]
        self.tfs: list[Counter[str]] = []
        lengths = []
        df: Counter[str] = Counter()
        for c in chunks:
            tokens = tokenize(f"{c.heading} {c.heading} {c.text}")
            tf = Counter(tokens)
            self.tfs.append(tf)
            lengths.append(len(tokens))
            df.update(tf.keys())
        self.lengths = lengths
        self.avgdl = sum(lengths) / max(1, len(lengths))
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def score(self, query_tokens: Sequence[str], i: int) -> float:
        tf, dl = self.tfs[i], self.lengths[i]
        s = 0.0
        for t in query_tokens:
            f = tf.get(t)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def search(self, query: str, k: int = 5) -> ScoredIds:
        q = [t for t in dict.fromkeys(tokenize(query)) if t in self.idf]
        if not q:
            return []
        scored = [(self.ids[i], self.score(q, i)) for i in range(len(self.ids))]
        scored = [x for x in scored if x[1] > 0]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]
