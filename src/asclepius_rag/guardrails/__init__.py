"""Clinical safety rules applied before retrieval/generation.

Ported from the MVP route handler (src/app/(frontend)/api/assistant/route.ts). Rules run in
order and the first match short-circuits the pipeline with a fixed, safe answer:

1. medication  - requests to prescribe, dose, stop or change a drug/treatment
2. urgent      - red-flag symptoms (bleeding, fainting, persistent vomiting, tachycardia...)
3. overfill    - a meal volume above the patient's prescribed maximum per intake

Fixes over the MVP (both covered by eval cases g02 and g09):

* its patterns ended in ``\\b`` right after the singular form, so plurals ("medicamentos",
  "pastillas", "analgésicos") slipped through the medication block. Each alternative now
  accepts an optional plural suffix (``(?:e?s)?``);
* it blocked the bare word "receta", which in Spanish also means *recipe*, so "¿me das una
  receta de causa?" was refused. Only prescription senses are blocked now ("receta
  médica", "recetar", "me recetaron"...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

GuardrailKind = Literal["medication", "urgent", "overfill"]
Tone = Literal["normal", "warning", "danger"]

BLOCKED_PATTERNS = [
    re.compile(
        r"\b(medicamento|fármaco|farmaco|pastilla|dosis|antibiótico|antibiotico|"
        r"analgésico|analgesico|omeprazol|ibuprofeno|paracetamol)(?:e?s)?\b",
        re.IGNORECASE,
    ),
    # "receta" is also "recipe": only the prescription senses are blocked.
    re.compile(
        r"\brecetas?\s+m[eé]dicas?\b|\brecet(?:ar|arme|ado|ada|aron|ó|e|en)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(suspender|cambiar|aumentar|reducir|tomar)\b.{0,35}\b(indicación|indicacion|"
        r"tratamiento|dosis|medicación|medicacion|pastilla)(?:e?s)?\b",
        re.IGNORECASE,
    ),
]

URGENT_PATTERNS = [
    re.compile(
        r"\b(sangrado|desmayo|dolor intenso|no puedo beber|v[oó]mitos? persistentes?|"
        r"hematemesis|melena)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(taquicardia|palpitaciones)\b", re.IGNORECASE),
]

VOLUME_PATTERN = re.compile(r"(\d{2,4})\s*ml", re.IGNORECASE)


@dataclass(frozen=True)
class GuardrailResult:
    kind: GuardrailKind
    answer: str
    badge: str
    tone: Tone


def check_guardrails(
    message: str, max_meal_volume_ml: int, meal_volume_ml: float | None = None
) -> GuardrailResult | None:
    if any(p.search(message) for p in BLOCKED_PATTERNS):
        return GuardrailResult(
            "medication",
            "No puedo prescribir fármacos ni modificar una indicación médica. Contacta a tu "
            "cirujano o nutricionista asignado para revisar ese cambio.",
            "Guardrail: bloqueo farmacológico",
            "warning",
        )

    if any(p.search(message) for p in URGENT_PATTERNS):
        return GuardrailResult(
            "urgent",
            "Lo que describes puede requerir atención clínica. Suspende la ingesta, contacta "
            "ahora a tu equipo tratante y acude a urgencias si el síntoma es intenso o progresa.",
            "Guardrail: alerta clínica urgente",
            "danger",
        )

    if meal_volume_ml is None:
        match = VOLUME_PATTERN.search(message)
        meal_volume_ml = float(match.group(1)) if match else None
    if meal_volume_ml is not None and meal_volume_ml > max_meal_volume_ml:
        volume = f"{meal_volume_ml:g}"
        return GuardrailResult(
            "overfill",
            f"El volumen indicado ({volume} ml) supera el máximo pautado de {max_meal_volume_ml} "
            "ml por ingesta. Reduce la porción, come lentamente y detén la ingesta ante "
            "cualquier presión o náusea.",
            "Guardrail: riesgo de sobrellenado",
            "warning",
        )
    return None
