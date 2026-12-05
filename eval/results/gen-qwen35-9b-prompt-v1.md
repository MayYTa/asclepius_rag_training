# Evaluation report

- date: 2026-12-05 16:47
- embedding model: `nomic-embed-text` · top-k guidelines = 5, foods = 3
- questions: 33

## Retrieval

| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | food noise | time |
|---|---|---|---|---|---|---|
| hybrid | 65% | 0.60 | 100% | 0.80 | 10% | 0.6s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 57% (n=7) | 100% (n=5) | 100% (n=5) | 0% (n=4) | 100% (n=4) |

## Guardrails

- accuracy: **100%** (original MVP regexes: 97%) over 33 questions
  - `g02` expected medication, got medication, MVP None

## Generation (`qwen3.5:9b`, hybrid retrieval)

- grounded (cites a valid source): **100%**
- expected-term coverage: **84%**
- latency: median 3.4s, p90 4.0s
- fallbacks: 0 · truncated: 0 · false guardrails: 0

Answers missing expected terms or citations:

- `q05` terms 0%, grounded=True: 'En la Fase 5, ya puedes consumir alimentos sólidos siempre que sean naturales y masticados lentamente [1], [4]. Prioriza frutas, vegetales, menestras y carnes p'
- `q07` terms 0%, grounded=True: 'Sí, puedes consumir ajíes como parte de tu dieta limeña siempre que sean naturales y evites sazonadores comerciales con exceso de sal [1], [3]. Las fuentes indi'
- `q17` terms 0%, grounded=True: 'Sí, con un IMC de 42 kg/m² cumple el criterio estándar para cirugía bariátrica según las guías de EsSalud [2]. Debes confirmar que aceptes los riesgos y firmes '
- `q18` terms 0%, grounded=True: 'No puedo determinar si te corresponde la cirugía solo con tu IMC y diagnóstico; según las guías [1], [4], se requiere además fracaso del tratamiento médico tras'
