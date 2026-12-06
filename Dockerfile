# Asclepius RAG API. The index (data/) is mounted, not baked in: it is built from source
# PDFs that are not redistributed (see data/sources.yaml) and is rebuilt with `ingest`.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ASCLEPIUS_DATA_DIR=/app/data \
    OLLAMA_HOST=http://ollama:11434 \
    ANONYMIZED_TELEMETRY=False

WORKDIR /app
# dependencies first, so code edits don't reinstall them
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[api]" \
 && useradd --create-home --uid 1000 app \
 && mkdir -p /app/data && chown app /app/data

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"
CMD ["uvicorn", "asclepius_rag.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
