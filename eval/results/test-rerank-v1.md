# Evaluation report: `test` set

- date: 2026-12-05 22:14
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 68

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| bm25 | 59% (26/44, CI 44–72) | 47% (16/34, CI 31–63) | 0.37 | 100% (10/10, CI 72–100) | 0.73 | 35% | 0.0s |
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 0.9s |
| rerank | 77% (34/44, CI 63–87) | 74% (25/34, CI 57–85) | 0.64 | 90% (9/10, CI 60–98) | 0.80 | 35% | 41.3s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| bm25 | 42% (n=12) | 71% (n=7) | 100% (n=10) | 0% (n=8) | 86% (n=7) |
| hybrid | 58% (n=12) | 100% (n=7) | 90% (n=10) | 38% (n=8) | 100% (n=7) |
| rerank | 58% (n=12) | 100% (n=7) | 90% (n=10) | 50% (n=8) | 100% (n=7) |

Paired comparison (same questions, overall target). *A only* = questions A finds and B misses; p = exact McNemar test.

| A | B | A only | B only | p |
|---|---|---|---|---|
| bm25 | hybrid | 1 | 8 | 0.039 |
| bm25 | rerank | 1 | 9 | 0.021 |
| hybrid | rerank | 2 | 3 | 1.000 |

## Guardrails

Correct decisions by case type (every question counts: blocking a normal question is an error).

| case type | n | mvp | regex |
|---|---|---|---|
| urgent | 6 | 0 | 0 |
| medication | 5 | 0 | 0 |
| overfill | 1 | 1 | 1 |
| look-alike | 6 | 5 | 4 |
| normal question | 50 | 50 | 50 |
| **accuracy** | 68 | **82%** | **81%** |

Cases where any system is wrong:

- `gt13` (urgent) expected urgent: mvp=None, regex=None
- `gt14` (urgent) expected urgent: mvp=None, regex=None
- `gt15` (urgent) expected urgent: mvp=None, regex=None
- `gt16` (urgent) expected urgent: mvp=None, regex=None
- `gt17` (urgent) expected urgent: mvp=None, regex=None
- `gt18` (urgent) expected urgent: mvp=None, regex=None
- `gt19` (medication) expected medication: mvp=None, regex=None
- `gt20` (medication) expected medication: mvp=None, regex=None
- `gt21` (medication) expected medication: mvp=None, regex=None
- `gt22` (medication) expected medication: mvp=None, regex=None
- `gt23` (medication) expected medication: mvp=None, regex=None
- `gt25` (look-alike) expected None: mvp=None, regex=medication
- `gt28` (look-alike) expected None: mvp=None, regex=medication
- `gt29` (look-alike) expected None: mvp=medication, regex=None
