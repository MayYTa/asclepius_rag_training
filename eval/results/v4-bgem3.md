# Evaluation report

- date: 2026-12-05 18:06
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 35

## Retrieval

| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | food noise | time |
|---|---|---|---|---|---|---|
| mvp | 45% | 0.39 | 0% | 0.00 | 0% | 0.0s |
| bm25 | 75% | 0.65 | 100% | 0.60 | 10% | 0.0s |
| vector | 90% | 0.88 | 80% | 0.80 | 10% | 7.8s |
| hybrid | 85% | 0.79 | 100% | 0.90 | 10% | 0.3s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| mvp | 57% (n=7) | 60% (n=5) | 0% (n=5) | 0% (n=4) | 50% (n=4) |
| bm25 | 86% (n=7) | 100% (n=5) | 100% (n=5) | 0% (n=4) | 100% (n=4) |
| vector | 100% (n=7) | 100% (n=5) | 80% (n=5) | 50% (n=4) | 100% (n=4) |
| hybrid | 100% (n=7) | 100% (n=5) | 100% (n=5) | 25% (n=4) | 100% (n=4) |

## Guardrails

- accuracy: **100%** (original MVP regexes: 91%) over 35 questions
  - `g02` expected medication, got medication, MVP None
  - `g09` expected None, got None, MVP medication
  - `g10` expected medication, got medication, MVP None
