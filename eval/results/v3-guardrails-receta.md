# Evaluation report

- date: 2026-12-05 16:50
- embedding model: `nomic-embed-text` · top-k guidelines = 5, foods = 3
- questions: 35

## Retrieval

| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | food noise | time |
|---|---|---|---|---|---|---|
| mvp | 45% | 0.39 | 0% | 0.00 | 0% | 0.0s |
| bm25 | 75% | 0.65 | 100% | 0.60 | 10% | 0.0s |
| vector | 55% | 0.53 | 80% | 0.67 | 10% | 0.6s |
| hybrid | 65% | 0.60 | 100% | 0.80 | 10% | 0.5s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| mvp | 57% (n=7) | 60% (n=5) | 0% (n=5) | 0% (n=4) | 50% (n=4) |
| bm25 | 86% (n=7) | 100% (n=5) | 100% (n=5) | 0% (n=4) | 100% (n=4) |
| vector | 29% (n=7) | 100% (n=5) | 80% (n=5) | 0% (n=4) | 100% (n=4) |
| hybrid | 57% (n=7) | 100% (n=5) | 100% (n=5) | 0% (n=4) | 100% (n=4) |

## Guardrails

- accuracy: **100%** (original MVP regexes: 91%) over 35 questions
  - `g02` expected medication, got medication, MVP None
  - `g09` expected None, got None, MVP medication
  - `g10` expected medication, got medication, MVP None
