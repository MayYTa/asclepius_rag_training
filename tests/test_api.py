from datetime import date, timedelta

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from asclepius_rag.api.app import Service, create_app
from asclepius_rag.config import Settings
from asclepius_rag.generation.llm import LLMResponse
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.rag import AsclepiusRAG
from asclepius_rag.retrieval.hybrid import Retriever

CHUNKS = [
    Chunk(id="g1", source_id="asmbs", organization="ASMBS", title="Guía", kind="guideline",
          language="es", heading="Proteína", text="Se recomiendan 60 a 80 g de proteína al día."),
    Chunk(id="g2", source_id="asmbs", organization="ASMBS", title="Guía", kind="guideline",
          language="es", heading="Líquidos", text="Separar los líquidos 30 minutos de las comidas."),
]


class EchoLLM:
    provider, model = "fake", "fake-1"

    def __init__(self):
        self.prompts = []

    def generate(self, messages):
        self.prompts.append(messages[-1]["content"])
        return LLMResponse("Necesitas 60 g de proteína [1].", self.model, self.provider, 0.01)


@pytest.fixture
def client_and_llm(monkeypatch):
    monkeypatch.setenv("API_WARMUP", "off")
    settings = Settings(guardrail_llm=False)
    llm = EchoLLM()
    rag = AsclepiusRAG(settings, retriever=Retriever(settings, chunks=CHUNKS), llm=llm,
                       retrieval_mode="bm25")
    app = create_app(settings, lambda s: Service(s, rag))
    with TestClient(app) as client:
        yield client, llm


def test_health(client_and_llm):
    client, _ = client_and_llm
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert r.headers["x-request-id"]


def test_ask_returns_mvp_shape_and_uses_profile(client_and_llm):
    client, llm = client_and_llm
    r = client.post("/ask", json={"message": "¿Cuánta proteína necesito?",
                                  "daysSinceSurgery": 30, "dailyProteinG": 70})
    assert r.status_code == 200, r.text
    body = r.json()
    for key in ("answer", "tone", "badge", "llmMode", "sources", "cited", "blocked", "urgent"):
        assert key in body
    assert body["cited"] == [1] and body["sources"][0]["id"] == "g1"
    assert "70 g proteína" in llm.prompts[-1]


def test_ask_guardrail_blocks_before_llm(client_and_llm):
    client, llm = client_and_llm
    r = client.post("/ask", json={"message": "¿Qué dosis de ibuprofeno tomo?"})
    assert r.status_code == 200 and r.json()["blocked"] is True
    assert llm.prompts == []


def test_overfill_from_meal_volume(client_and_llm):
    client, _ = client_and_llm
    r = client.post("/ask", json={"message": "¿Está bien esta sopa?", "mealVolumeMl": 400})
    assert r.json()["warning"] == "possible-overfill"


@pytest.mark.parametrize("payload", [
    {"message": ""},
    {"message": "x" * 5000},
    {"message": "hola", "unknownField": 1},
    {"message": "hola", "daysSinceSurgery": 10, "surgeryDate": "2026-01-01"},
    {"message": "hola", "surgeryDate": (date.today() + timedelta(days=3)).isoformat()},
    {"message": "hola", "retrievalMode": "magic"},
])
def test_ask_validation(client_and_llm, payload):
    client, _ = client_and_llm
    assert client.post("/ask", json=payload).status_code == 422


def test_search(client_and_llm):
    client, _ = client_and_llm
    r = client.post("/search", json={"query": "líquidos comidas", "mode": "bm25", "k": 1})
    assert r.status_code == 200
    assert [x["id"] for x in r.json()["results"]] == ["g2"]
