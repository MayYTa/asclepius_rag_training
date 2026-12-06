# Architecture

## Original MVP (Asclepius, Next.js + Payload CMS)

The RAG lived in one route handler, `src/app/(frontend)/api/assistant/route.ts`:

```
patient message
   │
   ├─► Guardrails (regex)
   │     ├─ medication / dosage request ──► fixed refusal  (tone: warning)
   │     ├─ urgent symptom (bleeding…)  ──► go to ER        (tone: danger)
   │     └─ meal volume > prescribed ml ──► overfill warning
   │
   ├─► Retrieval: lexical scoring over Payload `knowledge-sources` chunks
   │     score = Σ terms (heading hit ×2 + content hit ×1), top-5
   │
   ├─► Prompt: system persona + patient profile (phase, technique, targets)
   │           + numbered context chunks + question
   │
   ├─► LLM: Groq `openai/gpt-oss-120b` (temp 0.2, 450 tokens)
   │        → OpenRouter fallback → template answer if both fail
   │
   └─► Persist turn in `assistant-messages` (text, badge, tone, sources)
```

Limitations this repo addresses:

| MVP | This repo |
|---|---|
| ~9 hand-written chunks in `seed.ts` | Real guideline PDFs parsed and chunked by section |
| Embeddings computed (OpenAI) but **never used** for ranking | Hybrid retrieval: BM25 + vector (`bge-m3`) fused with RRF |
| Lexical scorer: substring hits, no stemming, food records not separated | BM25 with Spanish stemming; separate food collection gated on food names |
| Guardrail regexes missed plurals and refused recipe requests ("receta") | Plural-aware patterns, "receta" only as prescription, **plus an LLM safety classifier** (held-out: 11/11 urgent + medication caught, vs 0/11 for regex) |
| Hosted LLM only | Local Ollama (`qwen3.5:4b` / `9b`) or Groq, switched by config |
| No evaluation | Dev set + held-out test set of patient-style questions, CIs and paired tests, LLM faithfulness judge calibrated on hand labels, reports in `eval/results/` |
| Route handler inside the CMS app | Standalone FastAPI service + Docker Compose (Ollama, model pull, API) |

## This repo

```
data/sources.yaml ─► ingest/ (parse → chunk) ─► chunks.jsonl ─► embed ─► ChromaDB
                                                                          ├ asclepius_guidelines
                                                                          └ asclepius_foods
                                                                               │
question ─► guardrails/ (regex + LLM classifier) ─► retrieval/ (BM25 + vector → RRF
                │                                    [→ cross-encoder rerank]) ◄┘
                └─ urgent / medication / overfill ─► fixed MVP message (no retrieval, no LLM)
                               │
                               ▼
                         generation/ (prompt + Ollama | Groq)
                               │
                               ▼
                         api/ (FastAPI /ask, /search, /ready)   ·   eval/ (metrics, LLM judge)
                               │
                         docker-compose: ollama + model pull + api
```
