import itertools

import pytest

from asclepius_rag.ingest.chunker import chunk_text, split_sentences


def test_short_text_is_one_chunk():
    assert chunk_text("Una sola oración corta.") == ["Una sola oración corta."]


def test_chunks_respect_max_size():
    text = "\n\n".join(f"Párrafo número {i}. " + "Contenido clínico relevante. " * 8 for i in range(30))
    chunks = chunk_text(text, max_chars=600, overlap_chars=100)
    assert len(chunks) > 1
    assert all(len(c) <= 600 * 1.25 for c in chunks)


def test_overlap_carries_last_sentence():
    paras = [f"Idea {i} desarrollada. Cierre del párrafo {i}." for i in range(20)]
    chunks = chunk_text("\n\n".join(paras), max_chars=200, overlap_chars=60)
    for prev, nxt in itertools.pairwise(chunks):
        # the next chunk opens with the trailing sentence(s) of the previous one
        last_sentence = split_sentences(prev)[-1]
        opening = nxt.split("\n\n")[0]
        assert last_sentence in opening
        assert prev.endswith(opening[: opening.index(last_sentence) + len(last_sentence)])


def test_long_sentence_is_hard_wrapped():
    text = "palabra " * 500
    chunks = chunk_text(text, max_chars=300, overlap_chars=0)
    assert all(len(c) <= 300 for c in chunks)
    assert " ".join(chunks).split() == text.split()


def test_split_sentences_spanish():
    s = "Come despacio. ¿Tienes náuseas? Detén la ingesta. 30 minutos después, bebe agua."
    assert split_sentences(s) == [
        "Come despacio.", "¿Tienes náuseas?", "Detén la ingesta.", "30 minutos después, bebe agua."
    ]


def test_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_text("x", max_chars=100, overlap_chars=100)
