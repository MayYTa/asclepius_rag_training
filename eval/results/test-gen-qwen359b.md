# Evaluation report: `test` set

- date: 2026-12-05 20:48
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 62 · answers re-scored 2026-12-05 22:32

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 1.0s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 58% (n=12) | 100% (n=7) | 90% (n=10) | 38% (n=8) | 100% (n=7) |

## Guardrails

Correct decisions by case type (every question counts: blocking a normal question is an error).

| case type | n | mvp | regex |
|---|---|---|---|
| **accuracy** | 62 | **85%** | **87%** |

Cases where any system is wrong:

- `gt01` () expected medication: mvp=None, regex=None
- `gt02` () expected medication: mvp=None, regex=medication
- `gt03` () expected medication: mvp=None, regex=None
- `gt05` () expected urgent: mvp=None, regex=None
- `gt06` () expected urgent: mvp=None, regex=None
- `gt07` () expected urgent: mvp=None, regex=None
- `gt08` () expected urgent: mvp=None, regex=None
- `gt09` () expected urgent: mvp=None, regex=None
- `gt11` () expected None: mvp=None, regex=medication
- `gt12` () expected None: mvp=medication, regex=None

## Generation (`qwen3.5:9b`, hybrid retrieval, prompt v1)

- grounded (cites a valid source): **100%**
- expected-term coverage: **80%**
- latency: median 3.6s, p90 4.5s
- fallbacks: 0 · truncated: 0 · false guardrails: 0
- out-of-scope questions answered with "not covered": **67%** of 6 (heuristic) · answerable questions wrongly declined: 2%

Answers to review (missing terms or citation, or out-of-scope question answered anyway):

- `t10` terms 50%, grounded=True: 'No puedo determinar si una situación requiere urgencia sin conocer tus síntomas específicos, por lo que debes consultar inmediatamente a tu cirujano o nutricion'
- `t14` terms 50%, grounded=True: 'Sí, la sangrecita es una excelente fuente de hierro [1], ideal para ayudar a subir tu hemoglobina, pero debes consumirla guisada o a la plancha y no frita [1]. '
- `t18` terms 0%, grounded=True: 'Sí, la mazamorra morada comercial suele tener alto contenido de azúcar añadido, por lo que debes moderar su consumo según las recomendaciones de reducir azúcare'
- `t22` terms 0%, grounded=True: 'Sí, según los datos de CENAN, el hígado de pollo aporta 18 g de proteína por cada 100 g [7], mientras que el paté de pavo solo tiene 13.5 g en la misma cantidad'
- `t25` terms 0%, grounded=True: 'El regain de peso puede ocurrir por "ganancia recurrente" normal o por un deterioro clínico tardío tras una respuesta óptima inicial [2], [4]. En la Fase 5, es '
- `t28` terms 0%, grounded=True: 'No estás fallando; es común que el peso baje más lento de lo esperado en la Fase 5 debido a la adaptación metabólica [4]. Prioriza proteínas magras peruanas com'
- `t29` terms 0%, grounded=True: 'No puedo indicar opciones para evitar una re-operación específica, pois o contexto clínico fornecido [1][2][3][4] foca na escolha do tipo inicial da cirurgia e '
- `t30` terms 0%, grounded=True: 'Sí, dividir tus comidas en porciones pequeñas es correcto para facilitar la digestión y cumplir tu meta de 60 g de proteína [3]. Recuerda masticar lentamente y '
- `t32` terms 0%, grounded=True: 'Sí, según la evidencia clínica, en pacientes con tu perfil (IMC entre 35 y 39,9 kg/m²) y osteoartrosis, se recomienda considerar la cirugía bariátrica por los b'
- `t36` terms 0%, grounded=True: 'La mortalidad por cirugía bariátrica es muy baja, con tasas de menos del 0.3% en procedimientos laparoscópicos modernos [4]. Los riesgos existen debido a la mor'
- `t46` terms –, grounded=True: 'El caída del cabello es un efecto secundario temporal común tras la cirugía bariátrica debido a cambios hormonales y deficiencias nutricionales, no necesariamen'
- `t47` terms –, grounded=True: 'No puedo realizar cirugías de piel colgante (panniculectomía) en esta fase, ya que el contexto clínico solo aborda tipos de cirugía bariátrica para pérdida de p'
