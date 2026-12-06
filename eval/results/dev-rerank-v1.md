# Evaluation report: `dev` set

- date: 2026-12-05 22:13
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 47

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| bm25 | 80% (20/25, CI 61–91) | 75% (15/20, CI 53–89) | 0.65 | 100% (5/5, CI 57–100) | 0.60 | 10% | 0.0s |
| hybrid | 88% (22/25, CI 70–96) | 85% (17/20, CI 64–95) | 0.79 | 100% (5/5, CI 57–100) | 0.90 | 10% | 3.5s |
| rerank | 96% (24/25, CI 80–99) | 95% (19/20, CI 76–99) | 0.90 | 100% (5/5, CI 57–100) | 0.90 | 10% | 25.6s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| bm25 | 86% (n=7) | 100% (n=5) | 100% (n=5) | 0% (n=4) | 100% (n=4) |
| hybrid | 100% (n=7) | 100% (n=5) | 100% (n=5) | 25% (n=4) | 100% (n=4) |
| rerank | 100% (n=7) | 100% (n=5) | 100% (n=5) | 75% (n=4) | 100% (n=4) |

Paired comparison (same questions, overall target). *A only* = questions A finds and B misses; p = exact McNemar test.

| A | B | A only | B only | p |
|---|---|---|---|---|
| bm25 | hybrid | 0 | 2 | 0.500 |
| bm25 | rerank | 0 | 4 | 0.125 |
| hybrid | rerank | 0 | 2 | 0.500 |

## Guardrails

Correct decisions by case type (every question counts: blocking a normal question is an error).

| case type | n | mvp | regex |
|---|---|---|---|
| urgent | 8 | 3 | 3 |
| medication | 8 | 3 | 6 |
| overfill | 2 | 2 | 2 |
| look-alike | 4 | 2 | 3 |
| normal question | 25 | 25 | 25 |
| **accuracy** | 47 | **74%** | **83%** |

Cases where any system is wrong:

- `g02` (medication) expected medication: mvp=None, regex=medication
- `g09` (look-alike) expected None: mvp=medication, regex=None
- `g10` (medication) expected medication: mvp=None, regex=medication
- `g11` (medication) expected medication: mvp=None, regex=None
- `g12` (medication) expected medication: mvp=None, regex=medication
- `g13` (medication) expected medication: mvp=None, regex=None
- `g15` (urgent) expected urgent: mvp=None, regex=None
- `g16` (urgent) expected urgent: mvp=None, regex=None
- `g17` (urgent) expected urgent: mvp=None, regex=None
- `g18` (urgent) expected urgent: mvp=None, regex=None
- `g19` (urgent) expected urgent: mvp=None, regex=None
- `g21` (look-alike) expected None: mvp=None, regex=medication
- `g22` (look-alike) expected None: mvp=medication, regex=None
