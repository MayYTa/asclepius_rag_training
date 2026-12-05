"""Section-aware text extraction from guideline PDFs (PyMuPDF).

Pipeline per document:
  1. read every text line with its font size / bold flag (``extract_lines``);
  2. drop noise: small fonts (tables, footnotes), decorative sizes (pull-quotes),
     bare page numbers and running headers/footers repeated across pages;
  3. classify lines as headings (font size, bold, or regex patterns from the manifest);
  4. group body lines under the nearest heading, rebuilding paragraphs from PDF blocks
     and undoing end-of-line hyphenation (``build_sections``).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

from asclepius_rag.ingest.models import Section


@dataclass
class Line:
    page: int
    block: int
    text: str
    size: float
    bold: bool


@dataclass
class ProseConfig:
    pages: tuple[int, int] | None = None
    min_font_size: float = 0.0
    drop_font_sizes: list[float] = field(default_factory=list)
    font_headings: bool = True
    heading_min_size: float | None = None
    heading_patterns: list[str] = field(default_factory=list)
    skip_patterns: list[str] = field(default_factory=list)
    stop_patterns: list[str] = field(default_factory=list)
    parent_patterns: list[str] = field(default_factory=list)
    drop_patterns: list[str] = field(default_factory=list)
    columns: int = 1
    max_heading_chars: int = 140

    @classmethod
    def from_manifest(cls, parser: dict[str, Any]) -> ProseConfig:
        known = {k: v for k, v in parser.items() if k in cls.__dataclass_fields__}
        if "pages" in known and known["pages"] is not None:
            known["pages"] = tuple(known["pages"])
        return cls(**known)


# --------------------------------------------------------------------------- extraction


def _page_blocks(page: pymupdf.Page, columns: int) -> list[dict]:
    """Text blocks in reading order; multi-column pages are read column by column.

    Each block is assigned to the column containing its horizontal centre; blocks
    wider than 60% of the page (titles, banners) count as column 0.
    """
    blocks = page.get_text("dict")["blocks"]
    if columns <= 1:
        return blocks
    width = page.rect.width
    col_w = width / columns

    def column(b: dict) -> int:
        x0, _, x1, _ = b["bbox"]
        if x1 - x0 > 0.6 * width:
            return 0
        return min(columns - 1, int(((x0 + x1) / 2 - page.rect.x0) // col_w))

    return sorted(blocks, key=lambda b: (column(b), b["bbox"][1], b["bbox"][0]))


def extract_lines(
    pdf_path: Path, pages: tuple[int, int] | None = None, columns: int = 1
) -> list[Line]:
    doc = pymupdf.open(pdf_path)
    first, last = pages or (1, doc.page_count)
    lines: list[Line] = []
    block_id = 0
    for pno in range(first - 1, min(last, doc.page_count)):
        for block in _page_blocks(doc[pno], columns):
            if block.get("type") != 0:  # images
                continue
            block_id += 1
            for raw in block.get("lines", []):
                spans = [s for s in raw["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = " ".join("".join(s["text"] for s in raw["spans"]).split())
                main = max(spans, key=lambda s: len(s["text"]))
                bold = bool(main["flags"] & 16) or "bold" in main["font"].lower()
                lines.append(Line(pno + 1, block_id, text, round(main["size"], 1), bold))
    doc.close()
    return lines


def _norm_key(text: str) -> str:
    """Key for header/footer detection: ignore a page number glued to either end."""
    return re.sub(r"^\d+\s+|\s+\d+$", "", text.lower()).strip()


def remove_noise(lines: list[Line], cfg: ProseConfig) -> list[Line]:
    lines = [
        ln
        for ln in lines
        if ln.size >= cfg.min_font_size
        and ln.size not in cfg.drop_font_sizes
        and not re.fullmatch(r"[\d\s\W]{1,6}", ln.text)  # page numbers, bullets alone
        and not _any_match(cfg.drop_patterns, ln.text)
    ]
    # Running headers/footers: the same (digit-normalised) line on many pages.
    n_pages = len({ln.page for ln in lines}) or 1
    pages_by_key: dict[str, set[int]] = {}
    for ln in lines:
        pages_by_key.setdefault(_norm_key(ln.text), set()).add(ln.page)
    threshold = max(3, int(0.3 * n_pages))
    repeated = {k for k, pages in pages_by_key.items() if len(pages) >= threshold}
    return [
        ln
        for ln in lines
        if _norm_key(ln.text) not in repeated or _any_match(cfg.heading_patterns, ln.text)
    ]


def body_font_size(lines: list[Line]) -> float:
    weights: Counter[float] = Counter()
    for ln in lines:
        weights[ln.size] += len(ln.text)
    return weights.most_common(1)[0][0] if weights else 0.0


# --------------------------------------------------------------------------- structure


def _any_match(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def is_heading(line: Line, cfg: ProseConfig, body_size: float) -> bool:
    if len(line.text) > cfg.max_heading_chars:
        return False
    if _any_match(cfg.heading_patterns, line.text):
        return True
    if not cfg.font_headings:
        return False
    if cfg.heading_min_size is not None and line.size >= cfg.heading_min_size:
        return True
    return line.bold and line.size >= body_size - 0.05


def join_lines(parts: list[str]) -> str:
    """Join PDF lines into running text, undoing end-of-line hyphenation."""
    out = ""
    for part in parts:
        if out.endswith("-") and len(out) > 1 and out[-2].isalpha() and part[:1].islower():
            out = out[:-1] + part
        elif out:
            out += " " + part
        else:
            out = part
    return out


def build_sections(lines: list[Line], cfg: ProseConfig) -> list[Section]:
    body_size = body_font_size(lines)
    sections: list[Section] = []
    parent = ""  # current top-level heading (e.g. "Pregunta 3. ..."), from parent_patterns
    heading_parts: list[Line] = []  # heading lines of the current section
    paragraphs: list[list[str]] = []
    pages: list[int] = []
    skipping = False

    def flush() -> None:
        text = "\n\n".join(join_lines(p) for p in paragraphs if p).strip()
        if text and not skipping:
            heading = " › ".join(h for h in (parent, _heading_text(heading_parts)) if h)
            sections.append(Section(heading, text, min(pages), max(pages)))

    prev: Line | None = None
    prev_was_heading = False
    for ln in lines:
        if is_heading(ln, cfg, body_size):
            if _any_match(cfg.stop_patterns, ln.text):
                break
            if not prev_was_heading:  # a new heading closes the previous section
                flush()
                heading_parts, paragraphs, pages = [], [], []
            if _any_match(cfg.parent_patterns, ln.text):
                parent, heading_parts = ln.text, []
            else:
                heading_parts.append(ln)
            skipping = _any_match(cfg.skip_patterns, ln.text)
            prev_was_heading = True
        else:
            new_block = prev is not None and ln.block != prev.block
            ends_sentence = bool(paragraphs and paragraphs[-1]) and re.search(
                r"[.:!?»”)]$", paragraphs[-1][-1]
            )
            if prev is None or prev_was_heading or (new_block and ends_sentence):
                paragraphs.append([])
            paragraphs[-1].append(ln.text)
            pages.append(ln.page)
            prev_was_heading = False
        prev = ln
    flush()
    return sections


def _heading_text(parts: list[Line]) -> str:
    """Merge consecutive heading lines: same style = wrapped line, new style = sub-heading."""
    out: list[list[Line]] = []
    for ln in parts:
        if out and (out[-1][-1].size, out[-1][-1].bold) == (ln.size, ln.bold):
            out[-1].append(ln)
        else:
            out.append([ln])
    return " › ".join(join_lines([ln.text for ln in group]) for group in out)


def parse_prose_pdf(pdf_path: Path, cfg: ProseConfig) -> list[Section]:
    lines = remove_noise(extract_lines(pdf_path, cfg.pages, cfg.columns), cfg)
    return build_sections(lines, cfg)
