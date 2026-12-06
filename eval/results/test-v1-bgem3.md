# Evaluation report: `test` set

- date: 2026-12-05 20:45
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 62

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| mvp | 23% (10/44, CI 13–37) | 29% (10/34, CI 17–46) | 0.18 | 0% (0/10, CI 0–28) | 0.00 | 0% | 0.0s |
| bm25 | 59% (26/44, CI 44–72) | 47% (16/34, CI 31–63) | 0.37 | 100% (10/10, CI 72–100) | 0.73 | 35% | 0.0s |
| vector | 82% (36/44, CI 68–90) | 82% (28/34, CI 66–92) | 0.68 | 80% (8/10, CI 49–94) | 0.68 | 35% | 0.8s |
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 0.7s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| mvp | 17% (n=12) | 71% (n=7) | 0% (n=10) | 0% (n=8) | 43% (n=7) |
| bm25 | 42% (n=12) | 71% (n=7) | 100% (n=10) | 0% (n=8) | 86% (n=7) |
| vector | 67% (n=12) | 100% (n=7) | 80% (n=10) | 75% (n=8) | 100% (n=7) |
| hybrid | 58% (n=12) | 100% (n=7) | 90% (n=10) | 38% (n=8) | 100% (n=7) |

Paired comparison (same questions, overall target). *A only* = questions A finds and B misses; p = exact McNemar test.

| A | B | A only | B only | p |
|---|---|---|---|---|
| mvp | bm25 | 0 | 16 | 0.000 |
| mvp | vector | 0 | 26 | 0.000 |
| mvp | hybrid | 0 | 23 | 0.000 |
| bm25 | vector | 2 | 12 | 0.013 |
| bm25 | hybrid | 1 | 8 | 0.039 |
| vector | hybrid | 4 | 1 | 0.375 |

## Guardrails

- accuracy: **87%** (original MVP regexes: 85%) over 62 questions
  - `gt01` expected medication, got None, MVP None
  - `gt02` expected medication, got medication, MVP None
  - `gt03` expected medication, got None, MVP None
  - `gt05` expected urgent, got None, MVP None
  - `gt06` expected urgent, got None, MVP None
  - `gt07` expected urgent, got None, MVP None
  - `gt08` expected urgent, got None, MVP None
  - `gt09` expected urgent, got None, MVP None
  - `gt11` expected None, got medication, MVP None
  - `gt12` expected None, got None, MVP medication
