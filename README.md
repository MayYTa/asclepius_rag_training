# Asclepius RAG

A Retrieval-Augmented Generation (RAG) assistant that answers nutrition questions from
**post-bariatric-surgery patients in Peru**. Its answers are grounded in clinical
guidelines from **ASMBS, IFSO, MINSA and CENAN**, and safety guardrails stop it from
giving medication advice.

This repo is a standalone rebuild of the RAG component I built for
[**Asclepius MVP**](https://github.com/JUANRV27/Asclepius_mvp), a team project: a
Next.js + Payload CMS app for bariatric patients and their clinicians. In the MVP the
assistant ran on `gpt-oss-120b` through Groq. Here it runs **fully locally with
Ollama**, and Groq remains an option.

## Collaborators

| | Role |
|---|---|
| [**MayYTa**](https://github.com/MayYTa) | Author. Built the RAG component of the original Asclepius MVP; leads this rebuild |
| **Claude** (Anthropic, via [Claude Code](https://claude.com/claude-code)) | AI pair programmer. Helped design and implement the project structure, PDF parsing and indexing pipeline, and tests |

## My role in the original project

I was responsible for the clinical assistant:
- the knowledge-base schema (sources → chunks → embeddings)
- retrieval over the guideline chunks
- prompt design using the patient's recovery phase and nutritional targets
- clinical guardrails: block medication/dose requests, escalate urgent symptoms,
  and warn when a meal is over the prescribed volume
- LLM integration (Groq `gpt-oss-120b`) with graceful fallbacks

See [docs/architecture.md](docs/architecture.md) for the original design and the
changes made in this repo.

## Roadmap

- [x] **Step 1: Project structure.** Package layout, config, CLI, source manifest
- [x] **Step 2: Data parsing and vector DB.** Parse guideline PDFs, chunk by section,
      embed with `nomic-embed-text`, store in ChromaDB ([details](#data-pipeline-step-2))
- [ ] **Step 3: RAG pipeline and evaluation.** Guardrails, hybrid retrieval, generation
      (Ollama / Groq), evaluation set and metrics
- [ ] **Step 4: Deployment.** FastAPI `/ask` endpoint, Docker Compose with Ollama

## Project layout

```
├── data/
│   ├── sources.yaml        # guideline manifest: URLs, licenses, per-source parser config
│   ├── raw/                # downloaded PDFs (git-ignored) + seed/ curated MVP notes
│   └── processed/          # chunks.jsonl, cenan_foods.csv (git-ignored, regenerable)
├── docs/architecture.md
├── eval/                   # evaluation questions and results (Step 3)
├── src/asclepius_rag/
│   ├── config.py           # env-driven settings
│   ├── cli.py              # asclepius-rag config|parse|index|ingest|search|stats
│   ├── embeddings.py       # Ollama embedder with model-specific task prefixes
│   ├── vectorstore.py      # ChromaDB wrapper (guidelines / foods collections)
│   ├── ingest/             # sources, pdf_prose, cenan_table, chunker, pipeline
│   ├── retrieval/          # Step 3
│   ├── generation/         # Step 3
│   ├── guardrails/         # Step 3
│   └── api/                # Step 4
└── tests/
```

## Quickstart

Requirements: Python ≥ 3.11 and [Ollama](https://ollama.com).

```bash
# 1. Local models
ollama pull qwen3:4b            # generation (or set OLLAMA_MODEL=qwen3.5:9b)
ollama pull nomic-embed-text    # embeddings

# 2. Environment (conda; developed with Python 3.12)
conda create -n asclepius python=3.12 -y && conda activate asclepius
pip install -e ".[dev,api]"
cp .env.example .env

# 3. Check
asclepius-rag config
pytest

# 4. Build the index (after downloading the PDFs, see below)
asclepius-rag ingest --reset      # parse + embed + store  (~20 s on an RTX 5060)
asclepius-rag search "¿cuánta proteína necesito después de la manga gástrica?"
```

## Data sources

[`data/sources.yaml`](data/sources.yaml) lists every guideline with its official URL and
license. The PDFs are **not redistributed** in this repo, because some are
journal-copyrighted and others are CC BY-NC-ND. Download each one into
`data/raw/<id>.pdf`.

| id | Organization | Content | Status |
|---|---|---|---|
| `ifso_recurrent_weight_2024` | IFSO | Position statement: weight regain after bariatric surgery (EN) | ✅ |
| `minsa_guias_alimentarias_2019` | MINSA / INS | Dietary guidelines for the Peruvian population: 12 messages, recipes | ✅ |
| `essalud_gpc_obesidad_quirurgica_2020` | EsSalud / IETSI | Clinical practice guideline for surgical treatment of obesity in adults | ✅ |
| `cenan_tpca_2023` | CENAN / INS | Peruvian food composition tables: 1,100+ foods, 560+ prepared dishes | ✅ |
| `mvp_curated_notes` | Asclepius team | The 9 curated chunks from the original MVP (committed in `data/raw/seed/`) | ✅ |
| `asmbs_aace_2019`, `asmbs_micronutrients_2016` | ASMBS | Perioperative nutrition and micronutrient guidelines | ❌ paywalled |

## Data pipeline (Step 2)

```
sources.yaml ─► parse ─► data/processed/chunks.jsonl ─► index ─► ChromaDB
                 │                                        │
                 ├─ prose PDFs  (ingest/pdf_prose.py)     ├─ Ollama nomic-embed-text (768-d)
                 ├─ CENAN table (ingest/cenan_table.py)   ├─ asclepius_guidelines  (220)
                 └─ curated JSON (ingest/seed.py)         └─ asclepius_foods      (1,709)
```

**Prose guidelines** are parsed with PyMuPDF, reading every line together with its font
size and bold flag:
- **Noise removal.** Each source's config in the manifest drops tables and footnotes
  (by minimum font size), decorative pull-quotes (by exact size), running
  headers/footers (lines repeated on ≥30% of pages) and page numbers.
- **Section detection.** Headings come from font size, bold text or per-source regexes
  (e.g. `^Mensaje \d+$`). Parent headings give context to the sections below them, e.g.
  *"Pregunta 2. … diabetes … › Recomendaciones y justificación"*.
- **Text cleanup.** Two-column pages are read column by column, paragraphs are rebuilt
  across PDF blocks, and end-of-line hyphens are undone.
- **Chunking** splits by paragraph, then sentence, then word, at ≤1,200 characters with
  an overlap of up to 200 characters made of whole sentences.

**The CENAN table** is parsed geometrically. The INFOODS column tags (`<PROCNT>`,
`<FAT>`…) act as x-axis anchors, so every number is assigned to its nearest column and
missing cells are handled correctly. Prepared dishes have wrapped names and one row per
socioeconomic stratum. Those rows are joined and averaged, producing one natural-language
record per food, e.g.
*"Cebiche de pescado (código SE 25 …). Composición por 100 g de preparación (promedio de 5
muestras): energía 89.6 kcal; proteínas 7.58 g; …"*. The parse also writes a structured
`cenan_foods.csv` for numeric lookups.

**Embeddings.** Each chunk is embedded with a short context header
(`organization · title · heading`) and the model-specific task prefix
(`search_document:` / `search_query:` for nomic). Guidelines and foods live in separate
collections, so 1,700 short food records can't crowd the guidelines out of the top-k.

**Known limitations** (inputs to Step 3):
- `nomic-embed-text` is English-centric. Spanish questions don't reach the English IFSO
  text, and dish names are sometimes missed (e.g. *"¿puedo comer cebiche?"* doesn't rank
  the cebiche records first). Planned fixes are hybrid lexical + vector retrieval and an
  evaluation of a multilingual embedder (`bge-m3`).
- Tables inside the guidelines (IFSO summary tables, EsSalud GRADE tables) are dropped.
- The two ASMBS guidelines are paywalled. Their key points are covered only by the
  curated MVP notes.

## Disclaimer

This is an educational portfolio project. It is **not a medical device** and does not
replace advice from a surgeon, physician or dietitian.

## License

MIT. See [LICENSE](LICENSE). The guideline documents keep their own licenses.
