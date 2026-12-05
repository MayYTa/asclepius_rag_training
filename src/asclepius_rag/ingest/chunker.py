"""Split section text into overlapping, size-bounded chunks.

Strategy (recursive, structure-first):
  1. split on paragraph boundaries;
  2. paragraphs longer than ``max_chars`` are split on sentence boundaries;
  3. sentences longer than ``max_chars`` are hard-wrapped on words;
  4. units are packed greedily up to ``max_chars``; each new chunk starts with the
     last sentence(s) of the previous one (up to ``overlap_chars``) so that facts
     spanning a boundary stay retrievable.
"""

from __future__ import annotations

import re

_SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+(?=[\"“¿¡(\[]?[A-ZÁÉÍÓÚÑ0-9•])")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def _hard_wrap(text: str, max_chars: int) -> list[str]:
    words, out, cur = text.split(), [], ""
    for word in words:
        if cur and len(cur) + 1 + len(word) > max_chars:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        out.append(cur)
    return out


def _units(text: str, max_chars: int) -> list[str]:
    units: list[str] = []
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        if len(para) <= max_chars:
            units.append(para)
            continue
        for sentence in split_sentences(para):
            units.extend([sentence] if len(sentence) <= max_chars else _hard_wrap(sentence, max_chars))
    return units


def _tail(text: str, overlap_chars: int) -> str:
    """Last whole sentences of ``text`` fitting in ``overlap_chars`` (may be empty)."""
    tail: list[str] = []
    size = 0
    for sentence in reversed(split_sentences(text)):
        if size + len(sentence) > overlap_chars:
            break
        tail.insert(0, sentence)
        size += len(sentence) + 1
    return " ".join(tail)


def chunk_text(text: str, max_chars: int = 1200, overlap_chars: int = 200) -> list[str]:
    if overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be smaller than max_chars")
    chunks: list[str] = []
    cur = ""
    for unit in _units(text, max_chars):
        if cur and len(cur) + 2 + len(unit) > max_chars:
            chunks.append(cur)
            tail = _tail(cur, overlap_chars)
            cur = f"{tail} {unit}" if tail and len(tail) + 1 + len(unit) <= max_chars else unit
        else:
            cur = f"{cur}\n\n{unit}" if cur else unit
    if cur:
        chunks.append(cur)

    # Fold a tiny trailing chunk into its predecessor rather than indexing a fragment.
    if len(chunks) >= 2 and len(chunks[-1]) < max_chars // 5:
        merged = f"{chunks[-2]}\n\n{chunks[-1]}"
        if len(merged) <= int(max_chars * 1.25):
            chunks[-2:] = [merged]
    return chunks
