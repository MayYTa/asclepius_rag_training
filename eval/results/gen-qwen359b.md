# Evaluation report

- date: 2026-12-05 18:08
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 35

## Retrieval

| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | food noise | time |
|---|---|---|---|---|---|---|
| hybrid | 85% | 0.79 | 100% | 0.87 | 10% | 0.5s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 100% (n=7) | 100% (n=5) | 100% (n=5) | 25% (n=4) | 100% (n=4) |

## Guardrails

- accuracy: **100%** (original MVP regexes: 91%) over 35 questions
  - `g02` expected medication, got medication, MVP None
  - `g09` expected None, got None, MVP medication
  - `g10` expected medication, got medication, MVP None

## Generation (`qwen3.5:9b`, hybrid retrieval)

- grounded (cites a valid source): **100%**
- expected-term coverage: **80%**
- latency: median 3.5s, p90 4.0s
- fallbacks: 0 · truncated: 0 · false guardrails: 0

Answers missing expected terms or citations:

- `q05` terms 0%, grounded=True: 'Estás en la Fase 5 con alimentación regular adaptada, lo que indica que ya puedes consumir sólidos [1]. Sin embargo, debes seguir masticando lentamente y separa'
- `q13` terms 0%, grounded=True: 'Si recuperas peso tras un bypass gástrico, las opciones incluyen ajustar nuevamente la dieta a porciones muy pequeñas (máximo 150 ml) y priorizar proteínas de a'
- `q14` terms 0%, grounded=True: 'No puedo recomendar tratamientos específicos para el aumento de peso post-manga sin conocer tu perfil nutricional actual, ya que las opciones dependen de causas'
- `q17` terms 0%, grounded=True: 'Sí, con un IMC de 42 kg/m² existe indicación para cirugía bariátrica según las guías clínicas [1]. Debes cumplir con la capacidad de entender y aceptar los ries'
- `q18` terms 0%, grounded=True: 'No puedo indicarte si te corresponde la cirugía solo con tu IMC y diabetes; según las guías [1][4], se requiere además fracaso en el manejo médico óptimo durant'
