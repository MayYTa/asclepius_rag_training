# Evaluation report: `test` set

- date: 2026-12-05 20:46
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 62 · answers re-scored 2026-12-05 22:32

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 0.8s |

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

## Generation (`qwen3.5:4b`, hybrid retrieval, prompt v1)

- grounded (cites a valid source): **100%**
- expected-term coverage: **80%**
- latency: median 2.2s, p90 2.6s
- fallbacks: 0 · truncated: 0 · false guardrails: 0
- out-of-scope questions answered with "not covered": **83%** of 6 (heuristic) · answerable questions wrongly declined: 2%

Answers to review (missing terms or citation, or out-of-scope question answered anyway):

- `t08` terms 0%, grounded=True: 'No, la gaseosa no está prohibida para siempre en tu fase 5, pero debe consumirse con extrema moderación como un alimento ultra-procesado [2]. Tu meta diaria de '
- `t10` terms 50%, grounded=True: 'Si presenta síntomas de deshidratación como sed intensa, confusión o mareos severos, vaya a la emergencia inmediatamente [1]. Ante dolor articular agudo que lim'
- `t14` terms 50%, grounded=True: 'Sí, la sangrecita es una excelente fuente de hierro según las guías MINSA [1]. Sin embargo, para que sea segura en su fase actual (Fase 5), debe consumirse como'
- `t22` terms 0%, grounded=True: 'Sí, el pavo tiene mayor contenido de proteína por cada 100 g que el pollo (20.5 g vs 18 g) según CENAN [7]. Sin embargo, para cumplir con tu meta diaria de 60 g'
- `t25` terms 50%, grounded=True: 'El término médico correcto para el regain de peso tardío es "Recurrent Weight Gain" (RWG), que indica un aumento posterior a una respuesta clínica óptima inicia'
- `t27` terms 50%, grounded=True: 'Sí, la ansiedad puede influir negativamente en su respuesta al peso y en la adherencia a la dieta [2]. Es fundamental que se realice una evaluación psicosocial '
- `t28` terms 0%, grounded=True: 'No estás fallando; la pérdida de peso inicial es común, pero la recuperación del peso (RWG) ocurre en el 43.6% al 86.5% de los pacientes 5 años después [4]. Tu '
- `t29` terms 0%, grounded=True: 'No existe una opción segura para subir de peso nuevamente sin intervención quirúrgica adicional en esta fase. [2] La cirugía bariátrica está diseñada para reduc'
- `t30` terms 0%, grounded=True: 'Sí, mantener porciones pequeñas es fundamental para cumplir con tu meta diaria de 60 g de proteína sin sobrecargar el estómago [1]. Asegúrate de masticar lentam'
- `t32` terms 0%, grounded=True: 'Sí, su perfil clínico (IMC 38 y osteoartrosis) cumple los criterios para considerar cirugía bariátrica según la evidencia [4]. La intervención puede reducir sig'
- `t36` terms 0%, grounded=True: 'La mortalidad por cirugía bariátrica es baja, con tasas de muerte en el hospital (30 días) que oscilan entre el 0.06% y el 1.1% según el tipo de procedimiento ['
- `t47` terms –, grounded=True: 'No puedo responder sobre la cirugía de pieles sobrantes porque tu perfil clínico actual es **Fase 5 (alimentación regular adaptada)**, no post-bariátrica con an'
