"""Load the source manifest (data/sources.yaml)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from asclepius_rag.config import DATA_DIR, RAW_DIR

MANIFEST_PATH = DATA_DIR / "sources.yaml"


@dataclass(frozen=True)
class Source:
    id: str
    organization: str
    title: str
    url: str
    language: str
    year: int | None = None
    status: str = "available"
    access: str = ""
    parser: dict[str, Any] = field(default_factory=dict)

    @property
    def kind(self) -> str | None:
        return self.parser.get("kind")

    @property
    def path(self) -> Path:
        if "file" in self.parser:
            return RAW_DIR / self.parser["file"]
        return RAW_DIR / f"{self.id}.pdf"

    @property
    def is_ingestable(self) -> bool:
        return self.status != "unavailable" and self.kind is not None and self.path.exists()


def load_sources(manifest: Path = MANIFEST_PATH) -> list[Source]:
    raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    sources = []
    for entry in raw["sources"]:
        entry = dict(entry)
        entry["title"] = " ".join(str(entry["title"]).split())  # fold YAML '>-' blocks
        sources.append(Source(**entry))
    ids = [s.id for s in sources]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"Duplicate source ids in manifest: {sorted(duplicates)}")
    return sources
