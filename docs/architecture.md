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
| Embeddings computed (OpenAI) but **never used** for ranking | Hybrid retrieval: lexical + vector (nomic-embed-text) |
| Hosted LLM only | Local Ollama (qwen3 4b/9b) or Groq, switched by config |
| No evaluation | Question set with retrieval hit-rate and citation checks |

## This repo

```
data/sources.yaml ─► ingest/ (parse → chunk) ─► chunks.jsonl ─► embed ─► ChromaDB
                                                                          ├ asclepius_guidelines
                                                                          └ asclepius_foods
                                                                               │
question ─► guardrails/ ─► retrieval/ (lexical + vector, both collections) ◄───┘
                               │
                               ▼
                         generation/ (prompt + Ollama | Groq)
                               │
                               ▼
                         api/ (FastAPI /ask)   ·   eval/ (metrics)
```
