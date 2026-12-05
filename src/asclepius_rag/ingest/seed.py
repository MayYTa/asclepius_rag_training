"""Curated notes from the original MVP (data/raw/seed/*.json)."""

from __future__ import annotations

import json
from pathlib import Path

from asclepius_rag.ingest.models import Section


def load_curated(path: Path) -> list[Section]:
    data = json.loads(path.read_text(encoding="utf-8"))
    sections = []
    for doc in data["documents"]:
        for chunk in doc["chunks"]:
            heading = f"{doc['title']} › {chunk['heading']} (basado en {doc['based_on']})"
            sections.append(Section(heading=heading, text=chunk["content"].strip()))
    return sections
