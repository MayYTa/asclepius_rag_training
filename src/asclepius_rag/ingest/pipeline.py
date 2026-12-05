"""Ingestion pipeline: sources.yaml -> parsed chunks (JSONL) -> embeddings -> ChromaDB.

    parse  : PDFs / JSON  -> data/processed/chunks.jsonl (+ cenan_foods.csv)
    index  : chunks.jsonl -> Ollama embeddings -> ChromaDB collections

The two stages are separate so parsing can be inspected (and tested) without a
running Ollama server, and re-indexing with another embedding model does not
require re-parsing.
"""

from __future__ import annotations

import csv
import json
import logging
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from asclepius_rag.config import PROCESSED_DIR, Settings
from asclepius_rag.embeddings import OllamaEmbedder
from asclepius_rag.ingest.cenan_table import NUTRIENT_FIELDS, FoodRecord, parse_cenan_pdf
from asclepius_rag.ingest.chunker import chunk_text
from asclepius_rag.ingest.models import Chunk, Section
from asclepius_rag.ingest.pdf_prose import ProseConfig, parse_prose_pdf
from asclepius_rag.ingest.seed import load_curated
from asclepius_rag.ingest.sources import Source, load_sources
from asclepius_rag.vectorstore import FOODS, GUIDELINES, VectorStore

log = logging.getLogger(__name__)

CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"
FOODS_CSV_PATH = PROCESSED_DIR / "cenan_foods.csv"
MIN_SECTION_CHARS = 80  # drop leftover fragments (table captions, wrapped titles)


def _section_chunks(source: Source, sections: list[Section], kind: str,
                    max_chars: int, overlap_chars: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in sections:
        if len(section.text) < MIN_SECTION_CHARS and kind != "curated":
            continue
        for piece in chunk_text(section.text, max_chars, overlap_chars):
            chunks.append(Chunk(
                id=f"{source.id}:{len(chunks):04d}",
                source_id=source.id, organization=source.organization, title=source.title,
                kind=kind, language=source.language, heading=section.heading, text=piece,
                url=source.url, year=source.year,
                page_start=section.page_start, page_end=section.page_end,
            ))
    return chunks


def _food_chunks(source: Source, foods: list[FoodRecord]) -> list[Chunk]:
    return [
        Chunk(
            id=f"{source.id}:{i:04d}",
            source_id=source.id, organization=source.organization, title=source.title,
            kind="food", language=source.language, heading=food.group, text=food.to_text(),
            url=source.url, year=source.year, page_start=food.page, page_end=food.page,
        )
        for i, food in enumerate(foods)
    ]


def parse_source(source: Source, max_chars: int = 1200,
                 overlap_chars: int = 200) -> tuple[list[Chunk], list[FoodRecord]]:
    kind = source.kind
    if kind == "prose":
        sections = parse_prose_pdf(source.path, ProseConfig.from_manifest(source.parser))
        return _section_chunks(source, sections, "guideline", max_chars, overlap_chars), []
    if kind == "curated_json":
        return _section_chunks(source, load_curated(source.path), "curated",
                               max_chars, overlap_chars), []
    if kind == "food_table":
        pages = tuple(source.parser["pages"]) if "pages" in source.parser else None
        foods = parse_cenan_pdf(source.path, pages)
        return _food_chunks(source, foods), foods
    raise ValueError(f"{source.id}: unknown parser kind {kind!r}")


def write_chunks(chunks: list[Chunk], path: Path = CHUNKS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for chunk in chunks:
            fh.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")


def read_chunks(path: Path = CHUNKS_PATH) -> list[Chunk]:
    with path.open(encoding="utf-8") as fh:
        return [Chunk(**json.loads(line)) for line in fh if line.strip()]


def write_foods_csv(foods: list[FoodRecord], path: Path = FOODS_CSV_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["code", "name", "group", "page", "n_samples", *NUTRIENT_FIELDS])
        for f in foods:
            writer.writerow([f.code or "", f.name, f.group, f.page, f.n_samples,
                             *(f.nutrients.get(n, "") for n in NUTRIENT_FIELDS)])


def parse_all(only: list[str] | None = None, max_chars: int = 1200,
              overlap_chars: int = 200) -> list[Chunk]:
    all_chunks: list[Chunk] = []
    all_foods: list[FoodRecord] = []
    for source in load_sources():
        if only and source.id not in only:
            continue
        if source.status == "unavailable":
            log.warning("skip %-38s unavailable (%s)", source.id, source.access)
            continue
        if not source.is_ingestable:
            log.warning("skip %-38s file not found: %s", source.id, source.path)
            continue
        t0 = time.perf_counter()
        chunks, foods = parse_source(source, max_chars, overlap_chars)
        all_chunks.extend(chunks)
        all_foods.extend(foods)
        log.info("parsed %-38s %5d chunks  (%.1fs)", source.id, len(chunks),
                 time.perf_counter() - t0)
    write_chunks(all_chunks)
    if all_foods:
        write_foods_csv(all_foods)
    return all_chunks


def index_chunks(chunks: list[Chunk], settings: Settings, reset: bool = False) -> dict[str, int]:
    embedder = OllamaEmbedder(settings.ollama_embed_model, settings.ollama_host)
    embedder.check_available()
    store = VectorStore(settings.chroma_dir, settings.collection_prefix)

    groups = {
        GUIDELINES: [c for c in chunks if c.kind in ("guideline", "curated")],
        FOODS: [c for c in chunks if c.kind == "food"],
    }
    counts: dict[str, int] = {}
    for kind, group in groups.items():
        if reset:
            store.reset(kind)
        if not group:
            continue
        t0 = time.perf_counter()
        vectors = embedder.embed_documents([c.embedding_text() for c in group])
        store.upsert(kind, group, vectors, settings.ollama_embed_model)
        counts[kind] = len(group)
        log.info("indexed %-10s %5d chunks  (%.1fs, %s, dim=%d)", kind, len(group),
                 time.perf_counter() - t0, settings.ollama_embed_model, len(vectors[0]))
    return counts


def summarize(chunks: list[Chunk]) -> str:
    by_source = Counter(c.source_id for c in chunks)
    lines = [f"{'source':40} {'chunks':>6} {'avg chars':>9}"]
    for sid, n in by_source.items():
        avg = sum(len(c.text) for c in chunks if c.source_id == sid) / n
        lines.append(f"{sid:40} {n:6d} {avg:9.0f}")
    lines.append(f"{'TOTAL':40} {len(chunks):6d}")
    return "\n".join(lines)
