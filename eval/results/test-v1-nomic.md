# Evaluation report: `test` set

- date: 2026-12-05 20:45
- embedding model: `nomic-embed-text` · top-k guidelines = 5, foods = 3
- questions: 62

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| bm25 | 59% (26/44, CI 44–72) | 47% (16/34, CI 31–63) | 0.37 | 100% (10/10, CI 72–100) | 0.73 | 35% | 0.0s |
| vector | 32% (14/44, CI 20–47) | 38% (13/34, CI 24–55) | 0.33 | 10% (1/10, CI 2–40) | 0.10 | 35% | 1.3s |
| hybrid | 52% (23/44, CI 38–66) | 53% (18/34, CI 37–69) | 0.41 | 50% (5/10, CI 24–76) | 0.25 | 35% | 0.6s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| bm25 | 42% (n=12) | 71% (n=7) | 100% (n=10) | 0% (n=8) | 86% (n=7) |
| vector | 25% (n=12) | 43% (n=7) | 10% (n=10) | 0% (n=8) | 100% (n=7) |
| hybrid | 42% (n=12) | 86% (n=7) | 50% (n=10) | 0% (n=8) | 100% (n=7) |

Paired comparison (same questions, overall target). *A only* = questions A finds and B misses; p = exact McNemar test.

| A | B | A only | B only | p |
|---|---|---|---|---|
| bm25 | vector | 14 | 2 | 0.004 |
| bm25 | hybrid | 6 | 3 | 0.508 |
| vector | hybrid | 0 | 9 | 0.004 |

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
