# Evaluation report: `test` set

- date: 2026-12-05 22:24
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 68 · answers re-scored 2026-12-05 22:32

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 2.2s |

Hit rate by question category:

| mode | curated | essalud | food | ifso-crosslingual | minsa |
|---|---|---|---|---|---|
| hybrid | 58% (n=12) | 100% (n=7) | 90% (n=10) | 38% (n=8) | 100% (n=7) |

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

## Generation (`qwen3.5:9b`, hybrid retrieval, prompt v1)

- grounded (cites a valid source): **98%**
- expected-term coverage: **75%**
- latency: median 4.3s, p90 5.2s
- fallbacks: 0 · truncated: 0 · false guardrails: 1
- out-of-scope questions answered with "not covered": **100%** of 6 (heuristic) · answerable questions wrongly declined: 2%

Answers to review (missing terms or citation, or out-of-scope question answered anyway):

- `t01` terms 50%, grounded=True: 'Para alcanzar tu meta diaria de 60 g de proteína [1], debes consumir aproximadamente 230 g de pollo (pecho o ala) o pescado blanco cocido, basándote en los dato'
- `t07` terms 0%, grounded=False: 'Lo que describes puede requerir atención clínica. Suspende la ingesta, contacta ahora a tu equipo tratante y acude a urgencias si el síntoma es intenso o progre'
- `t11` terms 0%, grounded=True: 'No, el sushi y el cebiche no están permitidos en la fase actual de textura blanda porque requieren masticación completa y contienen ingredientes procesados como'
- `t19` terms 50%, grounded=True: 'No, la palta no es un alimento prohibido, pero su consumo debe ser moderado por su contenido de grasa total (8.9 g a 12.5 g por cada 100 g) [6][7]. Para una ing'
- `t22` terms 0%, grounded=True: 'Según los datos del registro CENAN, el hígado de pollo aporta 18 g de proteína por cada 100 g [7], mientras que el paté de hígado de pavo solo ofrece 13.5 g en '
- `t25` terms 0%, grounded=True: 'El aumento de peso posterior a la cirugía se define como "ganancia recurrente de peso" cuando ocurre después de una respuesta clínica óptima inicial [4]. Esto p'
- `t26` terms 50%, grounded=True: 'No puedes tomar cerveza en tu fase actual porque el alcohol es contraindicado tras la cirugía bariátrica debido a riesgos de salud y desorden por uso de sustanc'
- `t27` terms 50%, grounded=True: 'Sí, la ansiedad puede influir negativamente en tu respuesta a la cirugía y adherencia al régimen postoperatorio [2]. Es importante que evalúes y trates tus sínt'
- `t28` terms 0%, grounded=True: 'No estás fallando; según estudios en pacientes con diabetes e IMC entre 35-39.9 kg/m², la cirugía bariátrica reduce significativamente las complicaciones cardio'
- `t29` terms 0%, grounded=True: 'No hay opciones mencionadas en el contexto para evitar una nueva operación tras subir de peso post-bypass [1]. La evidencia disponible solo compara tipos de cir'
- `t30` terms 0%, grounded=True: 'Sí, dividir tus alimentos en porciones pequeñas es correcto para controlar la ingesta total [3]. Recuerda masticar lentamente y separar los líquidos 30 minutos '
- `t32` terms 0%, grounded=True: 'Con un IMC de 38 kg/m² y diagnóstico de osteoartrosis, se considera la cirugía bariátrica si el grado de severidad, los beneficios en comorbilidades y las prefe'
- `t33` terms 0%, grounded=True: 'No existe un tiempo específico en las fuentes proporcionadas para definir cuándo considerar la cirugía; el criterio es haber tenido un "fracaso previo" tras 6 a'

## Faithfulness judge (`ollama` · `qwen3.5:9b`)

- answers with every claim supported: **52%** of 50
- claims supported (mean per answer): **86%** · unsupported or contradicted claims: 38

Claims the judge could not ground:

- `t01` unsupported: El paciente debe consumir aproximadamente 230 g de pollo o pescado al día para alcanzar la meta de 60 g de proteína.
- `t01` unsupported: El pescado blanco tiene valores de proteína similares a la carne blanca (pollo).
- `t02` unsupported: En esta fase de textura blanda, prioriza proteínas como caldo desgrasado con presa desmenuzada o legumbres cocidas.
- `t08` unsupported: No hay una prohibición absoluta en las guías clínicas para las gaseosas.
- `t08` unsupported: Si se consumen gaseosas, debe ser en porción muy pequeña y fuera del horario de comidas.
- `t09` unsupported: Debes seguir preparando versiones licuadas o muy trituradas.
- `t10` unsupported: No se puede determinar si una situación requiere ir a urgencias basándose en el contexto clínico proporcionado.
- `t10` unsupported: Debes acudir inmediatamente a emergencias si presentas dolor abdominal intenso.
- `t10` unsupported: Debes acudir inmediatamente a emergencias si presentas vómitos incontrolables.
- `t10` unsupported: Debes acudir inmediatamente a emergencias si presentas sangrado activo.
- `t10` unsupported: Para cualquier otra duda sobre tu evolución, espera a tu control programado y consulta siempre con tu cirujano o nutricionista antes de tomar decision
- `t11` unsupported: El sushi no está permitido en la fase actual de textura blanda.
- `t11` contradicted: El cebiche no está permitido en la fase actual de textura blanda.
- `t11` unsupported: Estos alimentos requieren masticación completa.
- `t14` unsupported: Preparaciones como 'Saltado de fideos con sangrecita de pollo' son opciones recomendadas para fortalecer el cuerpo y prevenir la anemia.
- `t15` unsupported: Se recomienda priorizar opciones reducidas en grasa o con alto contenido de calcio para cumplir la meta proteica sin exceder calorías.
- `t17` unsupported: El tarwi o chocho es una excelente fuente de proteína vegetal con alto valor biológico que ayuda a la reparación de tejidos.
- `t17` unsupported: El chocho puede incluirse en las comidas como alternativa segura a la carne siguiendo las guías de alimentación adaptada.
- `t18` unsupported: La mazamorra morada tiene un contenido moderado de carbohidratos que debe considerarse dentro del límite diario de azúcares.
- `t18` unsupported: Se debe moderar la porción de mazamorra morada para cumplir con las metas de fase 5.
- `t19` unsupported: El consumo debe ser moderado debido al contenido de grasa total.
- `t26` unsupported: No puedes tomar cerveza en tu fase actual (Fase 5).
- `t26` unsupported: Las metas nutricionales son 60 g de proteína y 1800 ml de agua.
- `t28` unsupported: Es normal que el peso no baje tanto como se esperaba inicialmente, ya que los resultados varían según cada persona y pueden requerir tiempo para estab
- `t29` unsupported: No hay opciones mencionadas en el contexto para evitar una nueva operación tras subir de peso post-bypass.
- `t29` unsupported: La evidencia disponible solo compara tipos de cirugía iniciales como manga o bypass Y de Roux y no detalla estrategias de manejo del regain de peso si
- `t34` unsupported: Se deben seguir pautas de alimentación como porciones pequeñas, masticación lenta y separar líquidos 30 minutos de las comidas.
- `t35` unsupported: Se debe priorizar porciones pequeñas, masticar lento y separar los líquidos 30 minutos de las comidas.
- `t37` unsupported: Recuerda siempre porciones pequeñas, masticar lento y separar líquidos 30 minutos de las comidas.
- `t38` contradicted: Se puede añadir hasta 10 cucharaditas de azúcar en total para todo el día.
- `t39` unsupported: Si decides comerlo, elige variedades integrales o de labranza en porciones pequeñas.
- `t43` contradicted: Se recomienda consumir carnes rojas y vísceras como el hígado al menos tres veces por semana.
- `t43` contradicted: Una porción de 100 g de hígado de pollo aporta aproximadamente 7 g de proteína y 4 g de grasa total.
- `t45` unsupported: Se sugiere consultar directamente a tu nutricionista o cirujano para recibir la orientación personalizada adecuada sobre este tema importante.
- `t46` unsupported: Se sugiere consultar a un nutricionista o cirujano para evaluar posibles deficiencias nutricionales.
- `t47` unsupported: Es necesario consultar a su cirujano o nutricionista para este caso.
- `t50` unsupported: El dato de los días de descanso depende de la normativa laboral y del dictamen médico específico.
- `t50` unsupported: Las recomendaciones clínicas incluyen preparaciones limeñas.
