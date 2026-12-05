"""Data records produced by the ingestion pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Section:
    """A heading plus the body text under it, as read from a document."""

    heading: str
    text: str
    page_start: int | None = None
    page_end: int | None = None


@dataclass
class Chunk:
    """One retrievable unit, stored in data/processed/*.jsonl and in the vector DB."""

    id: str
    source_id: str
    organization: str
    title: str
    kind: str  # "guideline" | "food" | "curated"
    language: str
    heading: str
    text: str
    url: str = ""
    year: int | None = None
    page_start: int | None = None
    page_end: int | None = None

    def embedding_text(self) -> str:
        """Text sent to the embedding model: a short contextual header + the body.

        Prefixing the document title and section heading gives the vector the context
        that an isolated paragraph lacks ("contextual chunk headers").
        """
        header = f"{self.organization} · {self.title}"
        if self.heading:
            header += f" · {self.heading}"
        return f"{header}\n{self.text}"

    def metadata(self) -> dict[str, str | int]:
        """Flat metadata for the vector store (Chroma rejects None values)."""
        meta = asdict(self)
        meta.pop("text")
        meta.pop("id")
        return {k: v for k, v in meta.items() if v is not None}
