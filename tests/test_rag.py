import pytest

from asclepius_rag.config import PROCESSED_DIR, Settings
from asclepius_rag.evaluation import load_questions, validate_rules
from asclepius_rag.generation import LLMResponse, build_messages
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.patient import PatientProfile
from asclepius_rag.rag import AsclepiusRAG
from asclepius_rag.retrieval import Retriever

CHUNKS = [
    Chunk(id="g1", source_id="s", organization="IFSO", title="T", kind="guideline",
          language="en", heading="Diet", text="Eat 60 to 80 g of protein per day.", page_start=4),
    Chunk(id="g2", source_id="s", organization="MINSA", title="T", kind="guideline",
          language="es", heading="Agua", text="Bebe agua en sorbos pequeños.", page_start=9),
]


class FakeLLM:
    provider, model = "fake", "fake-1"

    def __init__(self, text="Necesitas 60 a 80 g de proteína [1].", fail=False):
        self.text, self.fail, self.messages = text, fail, None

    def generate(self, messages):
        self.messages = messages
        if self.fail:
            raise ConnectionError("down")
        return LLMResponse(self.text, self.model, self.provider, 0.01)


def make(llm):
    settings = Settings(guardrail_llm=False)  # regex layer only: no Ollama in unit tests
    return AsclepiusRAG(settings, Retriever(settings, chunks=CHUNKS), llm, retrieval_mode="bm25")


def test_answer_with_citations_and_api_shape():
    llm = FakeLLM()
    res = make(llm).ask("¿Cuánta protein necesito?", PatientProfile(days_since_surgery=20))
    assert res.llm_mode == "fake" and res.cited == [1]
    assert res.sources[0].organization == "IFSO"
    payload = res.to_dict()
    assert payload["llmMode"] == "fake" and payload["blocked"] is False
    user_msg = llm.messages[1]["content"]
    assert "Fase 2" in user_msg and "[1] IFSO — Diet (p. 4)" in user_msg


def test_guardrail_short_circuits_llm():
    llm = FakeLLM()
    res = make(llm).ask("¿Puedo tomar paracetamol?")
    assert res.guardrail == "medication" and res.to_dict()["blocked"] is True
    assert llm.messages is None  # the model never saw the question


def test_llm_failure_falls_back_to_template():
    res = make(FakeLLM(fail=True)).ask("¿Cuánta protein necesito?")
    assert res.llm_mode == "local-rag-fallback"
    assert "Respaldo clínico" in res.answer and "down" in res.notice


def test_out_of_range_citations_ignored():
    res = make(FakeLLM("Respuesta [1] [7].")).ask("protein")
    assert res.cited == [1]


def test_empty_question_rejected():
    with pytest.raises(ValueError):
        make(FakeLLM()).ask("   ")


def test_prompt_keeps_mvp_rules_and_handles_no_context():
    msgs = build_messages("hola", [], None)
    assert "Nunca prescribas fármacos" in msgs[0]["content"]
    assert "No hay fragmentos disponibles." in msgs[1]["content"]


@pytest.mark.skipif(not (PROCESSED_DIR / "chunks.jsonl").exists(),
                    reason="needs data/processed/chunks.jsonl (run `asclepius-rag parse`)")
def test_eval_rules_match_the_index():
    from asclepius_rag.ingest.pipeline import read_chunks

    assert validate_rules(load_questions(), read_chunks()) == []


def test_prompt_versions():
    from asclepius_rag.generation.prompt import build_messages

    assert Settings().prompt_version == "v2"
    v1 = build_messages("¿proteína?", [], prompt_version="v1")[0]["content"]
    v2 = build_messages("¿proteína?", [], prompt_version="v2")[0]["content"]
    assert v1.startswith("Eres Asistente Nutri") and v2.startswith("Eres Asistente Nutri")
    assert "Reglas de exactitud" in v2 and "Reglas de exactitud" not in v1
    with pytest.raises(ValueError):
        Settings(prompt_version="v9")
