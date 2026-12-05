"""Persistent vector store (ChromaDB) with one collection per kind of content.

* ``guidelines`` – guideline passages + curated notes (prose)
* ``foods``      – one record per food / dish from the CENAN composition tables

Keeping foods separate stops ~1,700 short nutrient records from crowding guideline
passages out of the top-k; retrieval (Step 3) queries both and merges.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from asclepius_rag.ingest.models import Chunk

GUIDELINES = "guidelines"
FOODS = "foods"


@dataclass
class Hit:
    id: str
    text: str
    metadata: dict
    distance: float

    @property
    def similarity(self) -> float:
        return 1.0 - self.distance


class VectorStore:
    def __init__(self, path: Path, prefix: str = "asclepius") -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self.prefix = prefix

    def _name(self, kind: str) -> str:
        return f"{self.prefix}_{kind}"

    def collection(self, kind: str, embed_model: str | None = None):
        meta = {"hnsw:space": "cosine"}
        if embed_model:
            meta["embed_model"] = embed_model
        col = self.client.get_or_create_collection(self._name(kind), metadata=meta)
        stored = (col.metadata or {}).get("embed_model")
        if embed_model and stored and stored != embed_model:
            raise RuntimeError(
                f"Collection {col.name!r} was built with {stored!r}, not {embed_model!r}. "
                "Re-run ingestion with --reset."
            )
        return col

    def reset(self, kind: str) -> None:
        if self._name(kind) in {c.name for c in self.client.list_collections()}:
            self.client.delete_collection(self._name(kind))

    def upsert(
        self, kind: str, chunks: Sequence[Chunk], embeddings: Sequence[Sequence[float]],
        embed_model: str, batch_size: int = 500,
    ) -> None:
        col = self.collection(kind, embed_model)
        for i in range(0, len(chunks), batch_size):
            part = chunks[i : i + batch_size]
            col.upsert(
                ids=[c.id for c in part],
                documents=[c.text for c in part],
                metadatas=[c.metadata() for c in part],
                embeddings=[list(e) for e in embeddings[i : i + batch_size]],
            )

    def query(self, kind: str, embedding: Sequence[float], k: int = 5,
              where: dict | None = None) -> list[Hit]:
        col = self.collection(kind)
        if col.count() == 0:
            return []
        res = col.query(query_embeddings=[list(embedding)], n_results=min(k, col.count()),
                        where=where)
        return [
            Hit(id_, doc, meta, dist)
            for id_, doc, meta, dist in zip(
                res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
            )
        ]

    def counts(self) -> dict[str, int]:
        return {c.name: c.count() for c in self.client.list_collections()}
