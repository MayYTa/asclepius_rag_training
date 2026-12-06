import pytest

from asclepius_rag.config import Settings
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.retrieval import Retriever, rrf
from asclepius_rag.retrieval.lexical import BM25Index, MVPLexicalScorer
from asclepius_rag.retrieval.text import tokenize


def C(id_, text, heading="", kind="guideline", source="src"):
    return Chunk(id=id_, source_id=source, organization="ORG", title="T", kind=kind,
                 language="es", heading=heading, text=text)


GUIDES = [
    C("g1", "Se requieren entre 60 y 80 g de proteína al día.", "Meta proteica"),
    C("g2", "Evita beber líquidos durante las comidas; espera 30 minutos.", "Líquidos"),
    C("g3", "Consume menestras como lentejas y frejoles varias veces por semana.", "Menestras"),
]
FOODS = [
    C("f1", "Cebiche de pescado (código SE 25; grupo: X). Composición: proteínas 7.6 g.",
      kind="food", source="cenan"),
    C("f2", "Cebiche de pescado con chicharrón de pota (código SE 26; grupo: X). proteínas 6.9 g.",
      kind="food", source="cenan"),
    C("f3", "Mango (código C 1; grupo: Frutas). proteínas 0.5 g.", kind="food", source="cenan"),
]


def test_tokenize_strips_accents_stopwords_and_stems():
    assert tokenize("¿Cuántas PROTEÍNAS necesito para comer?") == tokenize("proteína necesito")
    assert "para" not in tokenize("para", stem=False)


def test_bm25_ranks_matching_doc_first_and_handles_plurals():
    bm = BM25Index(GUIDES)
    assert bm.search("¿cuántas proteínas necesito?")[0][0] == "g1"
    assert bm.search("menestra")[0][0] == "g3"
    assert bm.search("xyzzy") == []


def test_mvp_scorer_weights_heading_double():
    scorer = MVPLexicalScorer(GUIDES)
    top_id, score = scorer.search("menestras")[0]
    assert top_id == "g3" and score == 3.0  # heading (2) + content (1)


def test_rrf_fuses_and_weights():
    a = [("x", 9.0), ("y", 5.0)]
    b = [("y", 0.9), ("z", 0.8)]
    assert rrf([a, b])[0][0] == "y"  # in both lists
    assert rrf([a, b], weights=[1.0, 0.0])[0][0] == "x"  # vector ignored


@pytest.fixture
def retriever():
    return Retriever(Settings(), chunks=GUIDES + FOODS)


def test_food_gating_uses_whole_words(retriever):
    assert retriever.mentions_food("¿Puedo comer cebiche?")
    assert not retriever.mentions_food("¿Cuánta proteína después de la manga?")  # manga≠mango
    assert not retriever.mentions_food("¿Cuánta proteína necesito?")              # generic word


def test_food_name_ranking_prefers_exact_name(retriever):
    res = retriever.retrieve("¿Cuánta proteína tiene el cebiche de pescado?", mode="bm25")
    assert res.foods[0].chunk.id == "f1"


def test_lexical_modes_need_no_ollama(retriever):
    res = retriever.retrieve("líquidos durante las comidas", mode="bm25", k=2)
    assert res.guidelines[0].chunk.id == "g2" and res.foods == []
    assert retriever._embedder is None  # vector side never touched


def test_unknown_mode(retriever):
    with pytest.raises(ValueError):
        retriever.retrieve("x", mode="magic")  # type: ignore[arg-type]


class BrokenEmbedder:
    def embed_query(self, text):
        raise RuntimeError("Ollama returned 0 embeddings for 1 inputs")


def test_hybrid_degrades_to_bm25_when_vector_side_fails():
    r = Retriever(Settings(), chunks=GUIDES + FOODS, embedder=BrokenEmbedder())
    res = r.retrieve("líquidos durante las comidas", mode="hybrid", k=2)
    assert res.guidelines[0].chunk.id == "g2"
    assert res.degraded and "BM25" in res.degraded
    with pytest.raises(RuntimeError):
        r.retrieve("líquidos", mode="vector")


class FakeReranker:
    def score(self, query, chunks):
        # prefers the "Menestras" chunk whatever the fused order was
        return [10.0 if c.id == "g3" else 0.0 for c in chunks]


class FakeEmbedder:
    def embed_query(self, text):
        return [0.0]


class FakeStore:
    def query(self, kind, vec, n):
        return []


def test_rerank_mode_reorders_candidates():
    r = Retriever(Settings(), chunks=GUIDES + FOODS, embedder=FakeEmbedder(), store=FakeStore(),
                  reranker=FakeReranker())
    res = r.retrieve("proteína y menestras", mode="rerank", k=2)
    assert res.guidelines[0].chunk.id == "g3"
