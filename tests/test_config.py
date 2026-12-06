import pytest

from asclepius_rag.config import Settings


def test_defaults_use_local_ollama(monkeypatch):
    for var in ("LLM_PROVIDER", "OLLAMA_MODEL", "TOP_K"):
        monkeypatch.delenv(var, raising=False)
    s = Settings()
    assert s.llm_provider == "ollama"
    assert s.ollama_model == "qwen3.5:9b"
    assert s.top_k == 5


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3.5:9b")
    monkeypatch.setenv("TOP_K", "8")
    s = Settings()
    assert s.ollama_model == "qwen3.5:9b"
    assert s.top_k == 8


def test_groq_requires_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        Settings()


def test_invalid_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        Settings()
