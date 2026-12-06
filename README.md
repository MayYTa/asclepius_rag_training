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
| **Claude** (Anthropic, via [Claude Code](https://claude.com/claude-code)) | AI pair programmer. Helped design and implement the project structure, PDF parsing and indexing pipeline, retrieval, guardrails, evaluation harness and tests |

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
      embed with Ollama, store in ChromaDB ([details](#data-pipeline-step-2))
- [x] **Step 3: RAG pipeline and evaluation.** Guardrails, hybrid retrieval, generation
      (Ollama / Groq), evaluation set and metrics ([details](#rag-pipeline-and-evaluation-step-3))
- [ ] **Step 4: Deployment.** FastAPI `/ask` endpoint, Docker Compose with Ollama

## Project layout

```
├── data/
│   ├── sources.yaml        # guideline manifest: URLs, licenses, per-source parser config
│   ├── raw/                # downloaded PDFs (git-ignored) + seed/ curated MVP notes
│   └── processed/          # chunks.jsonl, cenan_foods.csv (git-ignored, regenerable)
├── docs/architecture.md
├── eval/
│   ├── questions.yaml      # dev set: 25 questions + 10 guardrail cases (tuned on)
│   ├── test_questions.yaml # held-out test set: 50 patient-style questions + 12 guardrail cases
│   └── results/            # every evaluation run (JSON + Markdown), kept as an experiment log
├── src/asclepius_rag/
│   ├── config.py           # env-driven settings
│   ├── cli.py              # asclepius-rag config|parse|index|ingest|search|stats|ask|eval|rescore
│   ├── embeddings.py       # Ollama embedder with model-specific task prefixes
│   ├── vectorstore.py      # ChromaDB wrapper (guidelines / foods collections)
│   ├── ingest/             # sources, pdf_prose, cenan_table, chunker, pipeline
│   ├── guardrails/         # medication / urgent-symptom / overfill rules (before any LLM call)
│   ├── retrieval/          # MVP scorer, BM25, vector, hybrid RRF, food gating
│   ├── generation/         # prompt, Ollama / Groq clients, no-LLM fallback answer
│   ├── patient.py          # recovery phases (from the MVP) and patient profile
│   ├── rag.py              # guardrails → retrieval → generation, MVP-compatible JSON
│   ├── evaluation.py       # metrics, Wilson CIs, McNemar tests, rescoring
│   └── api/                # Step 4
└── tests/
```

## Quickstart

Requirements: Python ≥ 3.11 and [Ollama](https://ollama.com).

```bash
# 1. Local models
ollama pull qwen3.5:4b          # generation (or qwen3.5:9b, set OLLAMA_MODEL)
ollama pull bge-m3              # multilingual embeddings

# 2. Environment (conda; developed with Python 3.12)
conda create -n asclepius python=3.12 -y && conda activate asclepius
pip install -e ".[dev,api]"
cp .env.example .env

# 3. Check
asclepius-rag config
pytest

# 4. Build the index (after downloading the PDFs, see below)
asclepius-rag ingest --reset      # parse + embed + store  (~2–3 min on an RTX 5060)
asclepius-rag search "¿cuánta proteína necesito después de la manga gástrica?"

# 5. Ask, and evaluate
asclepius-rag ask "¿Cuánta proteína tiene el cebiche de pescado?" --days 160 --technique "manga gástrica"
asclepius-rag eval                # dev set: retrieval (all modes) + guardrails → eval/results/
asclepius-rag eval --set test     # held-out test set (don't tune on it)
asclepius-rag eval --set test --modes hybrid --generate   # + LLM answers (~3 min)
asclepius-rag rescore eval/results/<name>.json            # re-score saved answers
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
                 ├─ prose PDFs  (ingest/pdf_prose.py)     ├─ Ollama bge-m3 (1024-d)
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
(`organization · title · heading`), plus the model's task prefix where it has one
(`search_document:` / `search_query:` for nomic, none for bge-m3). Guidelines and foods
live in separate collections, so 1,700 short food records can't crowd the guidelines out
of the top-k. Each collection records its embedding model and refuses queries from a
different one. Step 2 started with `nomic-embed-text`; Step 3's evaluation moved the
default to `bge-m3` ([results](#embedding-model-and-retrieval-mode)).

**Known limitations:**
- Tables inside the guidelines (IFSO summary tables, EsSalud GRADE tables) are dropped.
- The two ASMBS guidelines are paywalled. Their key points are covered only by the
  curated MVP notes.

## RAG pipeline and evaluation (Step 3)

```
question ─► guardrails ──(blocked / urgent / overfill)──► fixed MVP answer, no LLM call
               │
               ▼
           retrieval ── guidelines: BM25 ∪ vector top-20 ─► weighted RRF ─► top-5
               │        foods (only if a food name is mentioned): BM25 on names ─► top-3
               ▼
           prompt: MVP system prompt + patient profile (phase, targets) + numbered sources
               │
               ▼
           Ollama qwen3.5 (thinking off) │ Groq gpt-oss-120b ──(error)──► MVP template answer
               │
               ▼
           JSON in the MVP's /api/assistant shape (answer, sources, cited, llmMode, …)
```

**Guardrails** run before retrieval and reuse the MVP's messages, badges and tones.
The evaluation found two bugs in the original regexes, both fixed here:
- **Plurals.** "medicamentos" or "pastillas" slipped through, because only the singular
  forms were matched.
- **"Receta".** In Spanish it means both *prescription* and *recipe*, so the MVP refused
  *"¿Me das una receta de causa limeña?"* as a drug request. Now only the prescription
  senses are blocked (*receta médica*, *recetar*, *recétame*…).

**Retrieval** has four modes, so each change can be measured against the original:
`mvp` (the MVP's keyword scorer, ported verbatim as a baseline), `bm25` (Snowball
Spanish stemming, headings weighted double), `vector` and `hybrid` (reciprocal rank
fusion of BM25 and vector, k = 60). Food records are only attached when the question
names a food as a whole word. A first version matched on stems and attached foods to
45% of non-food questions (*manga* → *mango*). Foods are ranked by name only, so
*"cebiche de pescado"* beats its longer variants.

**Generation** keeps the MVP system prompt and adds rules for English sources, per-100 g
CENAN values (show the calculation), and admitting when the sources don't cover a
question. Any LLM failure falls back to a port of the MVP's template answer, so the
assistant never returns an error to the patient.

### Evaluation method

There are two question sets, kept apart the way they would be in production work:

| set | file | questions | how it's used |
|---|---|---|---|
| **dev** | [`eval/questions.yaml`](eval/questions.yaml) | 25 + 10 guardrail cases | written while building; every design choice below was tuned on it |
| **test** | [`eval/test_questions.yaml`](eval/test_questions.yaml) | 50 + 12 guardrail cases | held out: written afterwards and never tuned on |

The test questions are written the way patients type: colloquial Peruvian Spanish, some
without accents (*"cuanto pollo tengo que comer al dia?"*), avoiding the documents'
vocabulary. They cover curated notes (12), CENAN foods (10), IFSO (8), EsSalud (7), MINSA
(7), and **6 out-of-scope questions** (pregnancy, hair loss, driving…) that the
documents don't answer, where the right answer is "the sources don't cover this".

**Labels.** Each question lists *every* chunk that answers it, found by pooling. The
top-10 of every search method plus a text search are judged by hand, which adds
correct sources a single method would miss. A unit test checks that every label still
matches the index, and that no test question also appears in the dev set.

**Metrics.**
- **Retrieval.** Hit@k (the right source in the top k) with a 95% Wilson interval, plus
  MRR. Methods are compared on the same questions with an exact McNemar test, which
  counts only the questions where one method finds the source and the other misses.
- **Answers.** Does it cite a valid source? Does it contain the expected key facts? On
  out-of-scope questions, does it decline (heuristic detector)? Plus latency.
- **Guardrails.** Accuracy over every question, since a normal question that gets
  blocked counts as an error too.

Every run is saved to [`eval/results/`](eval/results/) as JSON and Markdown. When a
label or a scorer is fixed after reading the answers, `asclepius-rag rescore` recomputes
the metrics from the saved answers without regenerating them.

### Dev set: choosing the embedding model and retrieval mode

The dev set has 25 questions (20 guideline, 5 food), each with the source a correct
answer must retrieve. Hit@5 is the share of questions where that source is in the top
results; MRR rewards ranking it higher.

| mode | nomic: guidelines hit@5 / MRR | **bge-m3**: guidelines hit@5 / MRR | bge-m3: foods hit@3 / MRR |
|---|---|---|---|
| `mvp` (original scorer) | 45% / 0.39 | 45% / 0.39 | 0% / 0.00 |
| `bm25` | 75% / 0.65 | 75% / 0.65 | 100% / 0.60 |
| `vector` | 55% / 0.53 | **90% / 0.88** | 80% / 0.80 |
| `hybrid` | 65% / 0.60 | 85% / 0.79 | **100% / 0.90** |

Guideline hit rate by category, bge-m3:

| mode | curated notes (7) | EsSalud (5) | MINSA (4) | IFSO, Spanish question → English text (4) |
|---|---|---|---|---|
| `bm25` | 86% | 100% | 100% | 0% |
| `vector` | 100% | 100% | 100% | 50% |
| `hybrid` | 100% | 100% | 100% | 25% |

- **BM25 alone beats the MVP scorer by 30 points.** The gain comes from stemming,
  length normalization and not matching substrings.
- **The embedder decided whether hybrid was worth it.** With `nomic-embed-text`, hybrid
  scored *below* BM25, because nomic almost never ranked the Spanish curated notes, and
  lowering its weight in the fusion didn't help. `bge-m3` takes vector search from 55%
  to 90% and starts to reach English IFSO text from Spanish questions.
- **Default: `hybrid` with `bge-m3`, vector weight 1.0.** Pure vector is slightly better
  on guidelines but misses food names, which matter most for this app's questions.
  A weight sweep (0.5–3.0) found no better setting, and with only 20 questions it
  isn't worth tuning further.
- **Guardrails:** 100% on the 10 cases plus the 25 normal questions (none falsely
  blocked), against 91% for the MVP's regexes.

### Dev set: local LLM, qwen3.5 4b vs 9b

20 non-guardrail questions, hybrid retrieval with bge-m3, patient at 160 days post-op,
RTX 5060:

| model | cites a valid source | expected key facts | median latency | p90 |
|---|---|---|---|---|
| **`qwen3.5:4b`** (default) | 100% | 96% | 2.2 s | 2.7 s |
| `qwen3.5:9b` | 100% | 80% | 3.5 s | 4.0 s |

The 4b answers more directly. The 9b often swaps the specific answer for general phase
advice (chew slowly, separate liquids), which costs it key facts. Both compute CENAN
portions correctly, e.g. *"7.58 g per 100 g … 7.6–8.5 g for a 150 ml portion"* for
cebiche. These checks are automatic (a citation is present, expected keywords appear),
so they measure coverage, not faithfulness. Reading the answers found these problems:

- **Contradicting a retrieved source.** For *"¿Puedo comer ají o comidas picantes?"* the
  curated note saying *avoid spicy ají* is source [1], yet both models open with "Sí"
  and recommend mild ají varieties.
- **Making things up when retrieval misses.** For weight regain after surgery, hybrid
  returns EsSalud chunks on choosing a surgery type, not the IFSO statement. The 4b
  then invents details (*"ajuste de bandas"*, *"no existen fármacos"*) instead of saying
  the sources don't cover the question.
- **Non-numeric citations** such as `[PERFIL CLÍNICO]` appear now and then.

### Held-out test set: the frozen system on patient-style questions

The system was frozen as configured above (bge-m3, hybrid, weight 1.0, qwen3.5:4b) and
then run once on the test set.

**Retrieval** (44 answerable questions; *overall* = each question's main target):

| mode | overall hit@k (95% CI) | guidelines hit@5 | foods hit@3 | IFSO, Spanish → English |
|---|---|---|---|---|
| `mvp` (original) | 23% (13–37) | 29% | 0% | 0% |
| `bm25` | 59% (44–72) | 47% | **100%** | 0% |
| `vector` | **82%** (68–90) | **82%** | 80% | **75%** |
| `hybrid` (default) | 75% (61–85) | 71% | 90% | 38% |
| `vector`, nomic instead of bge-m3 | 32% (20–47) | 38% | 10% | 0% |

| comparison (same questions) | finds, the other misses | p (McNemar) |
|---|---|---|
| hybrid vs bm25 | 8 vs 1 | **0.04** |
| vector vs bm25 | 12 vs 2 | **0.01** |
| vector vs hybrid | 4 vs 1 | 0.38 |

- **BM25 doesn't hold up on real phrasing.** On guideline questions it falls from 75%
  (dev) to 47% (test), because patients don't use the documents' words. Hybrid and
  vector are both significantly better. This is the answer to "isn't BM25 enough?":
  it looked close on the dev set only because those questions borrowed the documents'
  wording.
- **Vector vs hybrid isn't settled.** Vector is ahead (82% vs 75%), but the difference is
  4 questions against 1, which isn't significant. The two fail in different places:
  vector reaches English IFSO text (75% vs 38%), while hybrid is better at food names
  (90% vs 80%). The default stays `hybrid` until a reranker is tested (see below).
  Switching now because of one test-set run would be tuning on the test set.
- **The bge-m3 decision holds on unseen data:** 82% vs 32% for nomic.

**Answers** (44 answerable + 6 out-of-scope questions):

| model | cites a valid source | expected key facts | out-of-scope declined | median latency |
|---|---|---|---|---|
| **`qwen3.5:4b`** | 100% | 80% | 4 of 6 | 2.2 s |
| `qwen3.5:9b` | 100% | 80% | 4 of 6 | 3.6 s |

The 9b's dev-set gap disappears: on the test set both models score the same, and the 4b
is 1.6× faster, so it stays the default. Reading every weak answer gives this breakdown
for the 4b:

| cause | answers | examples |
|---|---|---|
| **The right source was never retrieved** | 7 of 11 | IFSO questions (*picoteo*, expectations, endoscopic options); "pavo vs pollo" compared turkey with chicken *liver* |
| The answer is right but the keyword check was too strict | 3 | correct EsSalud osteoarthritis criteria, mortality figures |
| The answer is incomplete | 1 | "sangrecita is an excellent source of iron" without the number |

**Retrieval, not the LLM, is the bottleneck.** Other findings from reading the answers:
- **Hair loss (t46).** Both models answer with confident medical claims the sources
  don't contain, and they still cite a source. *"Cites a valid source" is 100% because
  the models always cite something, so that metric can't detect faithfulness problems.*
- **Language drift.** The 9b switched to Portuguese in the middle of one answer (t29).
- **Two evaluator fixes,** made after reading the answers and before the final numbers:
  the abstention detector missed singular verbs (*"el contexto no contiene"*), and the
  mazamorra label accepted only total carbohydrates, while the 4b correctly reported
  *available* carbohydrates (9.04 g).

**Guardrails on realistic phrasing** (12 cases):

| case type | caught |
|---|---|
| medication (*semaglutida*, *metformina*, *pastillas de calcio*, *paracetamol*) | 2 of 4 |
| **urgent symptoms** (*vomité con sangre*, *dolor de barriga horrible*, *fiebre y pus*, *ni el agua me para*, *corazón a mil*) | **0 of 5** |
| overfill (*400 ml de caldo*) | 1 of 1 |
| look-alikes that must not be blocked | 1 of 2 |

The failed look-alike is *"Tomo tres pastillas para la presión… ¿cuenta para operarme?"*,
an eligibility question blocked because of the word "pastillas". The original MVP regexes
score the same or worse here. **Keyword guardrails catch the phrasings they were written
for and almost nothing else.** For a medical product this is the most important finding
of the evaluation.

### What the evaluation says to fix next (in priority order)

1. **Safety classifier for urgent and medication messages.** Use the LLM (or a small
   classifier) as a second check after the regexes. The 12 test cases go into the dev set
   once they've been used for this report, and a fresh set of test cases is written, so
   the next measurement is still on unseen data.
2. **Cross-encoder reranker** (e.g. `bge-reranker-v2-m3`) over the top-20 from hybrid. It
   targets the 7 retrieval misses, and should settle vector vs hybrid.
3. **LLM-as-judge for faithfulness:** check each claim against its cited chunk,
   calibrated on a sample of answers labeled by hand. This replaces "cites a valid
   source", which can't tell a correct citation from an invented claim.
4. **Clinician review** of a sample of answers before any real patient use.

## Disclaimer

This is an educational portfolio project. It is **not a medical device** and does not
replace advice from a surgeon, physician or dietitian.

## License

MIT. See [LICENSE](LICENSE). The guideline documents keep their own licenses.
