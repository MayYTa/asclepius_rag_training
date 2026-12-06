# Evaluation report: `dev` set

- date: 2026-12-05 22:19
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 47 · answers re-scored 2026-12-05 22:32

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| hybrid | 88% (22/25, CI 70–96) | 85% (17/20, CI 64–95) | 0.79 | 100% (5/5, CI 57–100) | 0.90 | 10% | 1.2s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 100% (n=7) | 100% (n=5) | 100% (n=5) | 25% (n=4) | 100% (n=4) |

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

## Generation (`qwen3.5:9b`, hybrid retrieval, prompt v1)

- grounded (cites a valid source): **100%**
- expected-term coverage: **96%**
- latency: median 3.9s, p90 4.7s
- fallbacks: 0 · truncated: 0 · false guardrails: 0

Answers to review (missing terms or citation, or out-of-scope question answered anyway):

- `q18` terms 0%, grounded=True: 'No puedo determinar si le corresponde la cirugía solo con su IMC y diagnóstico; según las guías [1], [4], también se requiere fracaso en el manejo médico óptimo'

## Faithfulness judge (`ollama` · `qwen3.5:9b`)

- answers with every claim supported: **72%** of 25
- claims supported (mean per answer): **93%** · unsupported or contradicted claims: 11

Claims the judge could not ground:

- `q05` unsupported: En la Fase 5 se deben priorizar preparaciones como pescado al horno o pollo a la parrilla.
- `q08` unsupported: Una porción de 150 ml equivale aproximadamente a 120-130 g.
- `q10` unsupported: 470 g de huevo entero sancochado equivalen a unos 5 huevos enteros grandes.
- `q11` unsupported: Las menestras son fuentes prioritarias recomendadas para alcanzar la meta diaria de 60 g de proteína.
- `q11` unsupported: La quinua cocida tiene una densidad proteica menor comparada con las menestras o proteínas animales.
- `q14` unsupported: No existe tratamiento farmacológico para revertir el aumento de peso post-manga.
- `q16` unsupported: El contexto clínico proporcionado no detalla específicamente qué evaluaciones nutricionales se realizan antes de una cirugía de revisión.
- `q16` unsupported: No se pueden listar las evaluaciones nutricionales sin inventar datos.
- `q17` unsupported: Se deben mantener porciones pequeñas.
- `q17` unsupported: Se debe masticar lento.
- `q17` unsupported: Se deben separar los líquidos 30 minutos de las comidas.
