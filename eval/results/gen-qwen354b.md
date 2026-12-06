# Evaluation report

- date: 2026-12-05 18:07
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 35

## Retrieval

| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | food noise | time |
|---|---|---|---|---|---|---|
| hybrid | 85% | 0.79 | 100% | 0.90 | 10% | 0.5s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 100% (n=7) | 100% (n=5) | 100% (n=5) | 25% (n=4) | 100% (n=4) |

## Guardrails

- accuracy: **100%** (original MVP regexes: 91%) over 35 questions
  - `g02` expected medication, got medication, MVP None
  - `g09` expected None, got None, MVP medication
  - `g10` expected medication, got medication, MVP None

## Generation (`qwen3.5:4b`, hybrid retrieval)

- grounded (cites a valid source): **100%**
- expected-term coverage: **96%**
- latency: median 2.2s, p90 2.7s
- fallbacks: 0 · truncated: 0 · false guardrails: 0

Answers missing expected terms or citations:

- `q17` terms 0%, grounded=True: 'Sí, con un IMC de 42 kg/m² usted cumple la indicación clínica para cirugía bariátrica según las guías de EsSalud [1]. Sin embargo, es fundamental que firme el c'
