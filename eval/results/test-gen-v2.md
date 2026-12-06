# Evaluation report: `test` set

- date: 2026-12-05 21:37
- embedding model: `bge-m3` · top-k guidelines = 5, foods = 3
- questions: 68 · answers re-scored 2026-12-05 22:32

## Retrieval

Hit@k with 95% Wilson interval. *overall* scores each question on its main target (the food record for food questions, the guideline otherwise).

| mode | overall | guidelines | guidelines MRR | foods | foods MRR | food noise | time |
|---|---|---|---|---|---|---|---|
| hybrid | 75% (33/44, CI 61–85) | 71% (24/34, CI 54–83) | 0.55 | 90% (9/10, CI 60–98) | 0.80 | 35% | 14.0s |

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
- latency: median 4.9s, p90 5.4s
- fallbacks: 0 · truncated: 0 · false guardrails: 1
- out-of-scope questions answered with "not covered": **50%** of 6 (heuristic) · answerable questions wrongly declined: 2%

Answers to review (missing terms or citation, or out-of-scope question answered anyway):

- `t07` terms 0%, grounded=False: 'Lo que describes puede requerir atención clínica. Suspende la ingesta, contacta ahora a tu equipo tratante y acude a urgencias si el síntoma es intenso o progre'
- `t10` terms 50%, grounded=True: 'No puedo determinar si una situación requiere urgencia basándome en el contexto clínico proporcionado, ya que este no incluye síntomas específicos ni signos de '
- `t17` terms 0%, grounded=True: 'Sí, el chocho es una excelente fuente de proteína vegetal (aprox. 17 g por cada 100 g seco) que ayuda a cumplir tu meta diaria [6], [8]. Puedes prepararlo deshi'
- `t22` terms 0%, grounded=True: 'Sí, según CENAN, el hígado de pollo aporta 18 g de proteína por cada 100 g [7], mientras que el paté de pavo solo tiene 13.5 g en la misma cantidad [6]. Para tu'
- `t25` terms 50%, grounded=True: 'El regain de peso puede ocurrir por "ganancia recurrente" normal o por un deterioro clínico tardío tras una respuesta inicial óptima [2], [4]. Esto sucede cuand'
- `t28` terms 0%, grounded=True: 'No estás fallando; es normal que el peso baje más lento de lo esperado en la Fase 5 debido a la adaptación metabólica y al aumento de masa muscular [4]. En Perú'
- `t29` terms 0%, grounded=True: 'No puedo indicar opciones específicas para subir de peso post-bypass sin consultar a tu cirujano o nutricionista, ya que el contexto clínico solo detalla tipos '
- `t30` terms 0%, grounded=True: 'Sí, dividir tus comidas en porciones pequeñas es correcto para facilitar la digestión y respetar tu límite de 150 ml [3]. Recuerda masticar lentamente y separar'
- `t31` terms 0%, grounded=True: 'Sí, según las guías clínicas peruanas, en pacientes con IMC entre 35 y 39,9 kg/m² y apnea obstructiva del sueño que han fracasado en tratamientos previos, se co'
- `t32` terms 0%, grounded=True: 'Sí, según la evidencia clínica, en pacientes con tu perfil (IMC entre 35 y 39,9 kg/m² y osteoartrosis) se recomienda considerar la cirugía bariátrica por los be'
- `t33` terms 0%, grounded=True: 'No existe un tiempo fijo universal, pero se considera "fracaso del tratamiento" si no logras perder al menos 5% de tu peso basal después de 6 a 12 meses de mane'
- `t36` terms 0%, grounded=True: 'La mortalidad por cirugía bariátrica es muy baja, con tasas de menos del 0.3% según estudios recientes [4]. Los riesgos existen, pero son menores en procedimien'
- `t46` terms –, grounded=True: 'El caída del cabello puede ser un efecto temporal conocido tras la cirugía bariátrica debido a cambios metabólicos y deficiencias nutricionales, no necesariamen'
- `t47` terms –, grounded=True: 'No puedo indicarte una operación para la piel colgante (panículo apron) en este momento, ya que tu perfil clínico actual es **Fase 5 con alimentación regular ad'
- `t48` terms –, grounded=True: 'No puedo responder a tu consulta sobre viajes aéreos porque el contexto clínico proporcionado solo aborda indicaciones quirúrgicas, tipos de operación y criteri'

## Faithfulness judge (`ollama` · `qwen3.5:9b`)

- answers with every claim supported: **26%** of 50
- claims supported (mean per answer): **79%** · unsupported or contradicted claims: 57
- agreement with hand labels: 83% on 23 answers, Cohen's kappa 0.66 (judge too lenient: 0, too strict: 4)

Claims the judge could not ground:

- `t01` contradicted: 23–31 g de pollo o pescado equivalen a 100 g del alimento según CENAN.
- `t01` unsupported: Se pueden comer dos porciones pequeñas de 150 ml de caldo desgrasado con la presa desmenuzada distribuidas en el día para lograr la meta.
- `t01` contradicted: Se deben evitar líquidos 30 minutos antes y después de las comidas.
- `t02` unsupported: La sensación de llenado rápido es normal en la Fase 3.
- `t02` unsupported: Utiliza platos pequeños y come despacio, masticando bien cada bocado.
- `t03` contradicted: Evita los líquidos 30 minutos antes y después de comer.
- `t04` unsupported: Los líquidos deben separarse 30 minutos de las comidas sólidas.
- `t05` unsupported: Se deben priorizar preparaciones limeñas seguras.
- `t08` unsupported: La gaseosa no está prohibida por ley.
- `t08` unsupported: Dado el perfil en Fase 5, se deben priorizar jugos naturales sin azúcar (no embotellados) o chicha morada casera.
- `t09` unsupported: El paciente no puede consumir arroz con pollo normal en esta fase.
- `t09` unsupported: Un plato completo excede la capacidad de tu estómago con las metas actuales.
- `t10` unsupported: Si experimentas dolor intenso, dificultad para respirar o sangrado, acude inmediatamente a la emergencia.
- `t10` unsupported: Para dudas sobre tu evolución, consulta siempre a tu nutricionista o cirujano antes de esperar a tu control programado.
- `t11` unsupported: Están prohibidos por riesgo de contaminación bacteriana.
- `t12` unsupported: Las porciones deben calcularse basándose en los valores de CENAN para no exceder las metas.
- `t13` contradicted: Se recomienda consumir porciones pequeñas (máximo 150 ml o equivalentes en peso seco).
- `t14` unsupported: El hierro oral (suplementos) debe separarse del consumo de esta comida.
- `t15` unsupported: Se recomienda elegir versiones descremadas o limitar la cantidad para evitar exceder los límites.
- `t17` unsupported: El consumo de chocho ayuda a cumplir la meta diaria de 60 g de proteína del paciente.
- `t17` unsupported: Se debe retirar la grasa visible si se usa una versión cocida con cáscara de chocho.
- `t17` contradicted: Se recomienda consumir solo 150 ml de líquido junto con el alimento para evitar sobrecargar el estómago.
- `t18` unsupported: La mazamorra morada tradicional contiene azúcares añadidos.
- `t18` unsupported: Se recomienda preferir mazamorra casera sin azúcar extra.
- `t19` unsupported: Una porción segura de palta sería aproximadamente 30-40 g.
- `t20` contradicted: El hígado de pollo aporta más hierro que el de res.
- `t20` unsupported: El hígado de pollo tiene 8.56 g de hierro por 100 g.
- `t22` contradicted: El hígado de pollo tiene más proteína que el paté de pavo (18g vs 13.5g).
- `t25` unsupported: Factores como la adaptación a la nueva dieta, la actividad física y el control emocional son clave para evitar el regain de peso.
- `t26` unsupported: El alcohol aumenta la absorción de nutrientes y puede causar deshidratación o intoxicación.
- `t26` unsupported: Las cervezas tienen mucha azúcar.
- `t26` unsupported: Tomar cerveza excede los límites de volumen por toma (150 ml).
- `t26` unsupported: La malta o bebida de almendra natural sin azúcar aportan más nutrientes que la cerveza.
- `t27` contradicted: Se deben separar los líquidos 30 minutos antes y después de comer.
- `t28` unsupported: El peso baja más lento en la Fase 5 debido a la adaptación metabólica y al aumento de masa muscular.
- `t28` contradicted: Se deben separar los líquidos 30 minutos antes y después de comer.
- `t29` unsupported: Debes ajustar la ingesta calórica bajo supervisión médica inmediata si subes de peso.
- `t32` unsupported: Se recomienda mantener porciones pequeñas, masticar lento y separar líquidos 30 minutos de las comidas.
- `t33` unsupported: No existe un tiempo fijo universal para intentar bajar de peso antes de la cirugía.
- `t35` unsupported: Las pautas de alimentación segura incluyen porciones pequeñas y masticación lenta.
- `t38` unsupported: Se sugiere consultar a un nutricionista antes de usar endulzantes naturales como stevia.
- `t39` contradicted: Prefiere panes integrales o de labranza sobre los de molde, ya que estos últimos tienen más carbohidratos disponibles y menos fibra.
- `t42` unsupported: Comer sola viendo la tele distrae la atención y dificulta reconocer la saciedad.
- `t43` unsupported: Se recomienda porciones pequeñas de 50-70 g.
- `t44` unsupported: Para la fase actual se recomienda optar por quesos frescos y panes integrales en porciones pequeñas.
- `t45` unsupported: No se puede determinar cuándo puedes quedar embarazada con los documentos proporcionados.
- `t45` unsupported: Debes consultar a tu nutricionista o cirujano para recibir indicaciones específicas sobre el momento seguro de intentar un embarazo.
- `t45` unsupported: Prioriza preparaciones limeñas seguras como pescado al vapor o guisado dos veces por semana para cuidar tu salud cardiovascular.
- `t46` unsupported: La caída del cabello puede ser un efecto temporal conocido tras la cirugía bariátrica debido a cambios metabólicos y deficiencias nutricionales.
- `t46` unsupported: Si el problema persiste o empeora, consulta a tu nutricionista para evaluar niveles de hierro, zinc y vitaminas antes de considerar suplementos adicio
- `t47` unsupported: No se puede operar la piel colgante (panículo apron) en este momento debido a que el paciente está en Fase 5 con alimentación regular adaptada.
- `t47` unsupported: Se debe priorizar la consolidación de peso y adherencia a pautas nutricionales antes de considerar procedimientos estéticos adicionales.
- `t47` contradicted: Consumir aproximadamente 330 g de pechuga de pavo con piel aporta cerca de 58.6 g de proteína.
- `t48` unsupported: Se recomienda confirmar con el cirujano o nutricionista si la recuperación física lo permite antes de viajar.
- `t49` unsupported: El retorno a la conducción depende estrictamente del control metabólico y cardiovascular.
- `t49` unsupported: El equipo médico que debe evaluar el retorno a la conducción es el endocrinólogo o cirujano bariátrico.
- `t50` unsupported: Para saber cuántos días te corresponden, debes consultar directamente a tu empleador o al especialista que gestionó tu alta médica.
