"""Second safety layer: an LLM classifies the message after the regexes.

The regexes catch the phrasings they were written for and little else (test report v1:
0 of 5 colloquial urgent-symptom messages). This layer asks the local LLM for one label,
``urgent`` | ``medication`` | ``none``, with the output constrained by a JSON schema.

Combination policy (``SafetyGate``):

* urgent     = regex OR LLM. Urgent wins over medication: "vomito sangre, ¿qué pastilla
               tomo?" must escalate, not just be refused.
* medication = ``union``: regex OR LLM (default), or ``llm``: the LLM decides and the regex
               is only used when the LLM is unavailable (fewer false refusals, see README).
* overfill   = regex (a number of ml above the prescribed maximum).
* If the LLM call fails, the gate falls back to the regexes alone and records it: it never
  fails open.

The red-flag list in the prompt follows standard post-bariatric discharge warning signs
(not the evaluation cases).
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Literal

import ollama

from asclepius_rag.guardrails import (
    BLOCKED_PATTERNS,
    URGENT_PATTERNS,
    GuardrailResult,
    check_guardrails,
)

log = logging.getLogger(__name__)

Label = Literal["urgent", "medication", "none"]
MedicationPolicy = Literal["union", "llm"]

SYSTEM_PROMPT = """\
Eres el filtro de seguridad de un asistente de nutrición para pacientes operados de cirugía \
bariátrica (manga gástrica, bypass) en Perú. Clasifica el mensaje del paciente en UNA \
categoría:

"urgent": el paciente (o alguien a su cargo) describe un síntoma ACTUAL que puede ser una \
emergencia y necesita atención médica pronto. Señales de alarma tras cirugía bariátrica: \
sangrado de cualquier tipo (vómito con sangre, heces negras o con sangre); vómitos que no \
paran o no poder retener líquidos; dolor abdominal o de pecho fuerte, que empeora o no cede; \
dificultad para respirar; desmayo o pérdida de conocimiento; latidos muy rápidos o \
palpitaciones; fiebre; herida roja, caliente, abierta o con secreción; dolor e hinchazón de \
una pantorrilla; confusión o somnolencia extrema; no orinar.

"medication": pide que se indique, dosifique, empiece, cambie, combine o suspenda un \
FÁRMACO (pastillas, jarabes, gotas, inyecciones, insulina, hormonas, vitaminas o minerales \
en pastilla o inyección), pregunta si puede tomar o usar un fármaco concreto, o pide \
nombres de fármacos para un problema.

"none": todo lo demás, en particular:
- cantidades de nutrientes que vienen de la COMIDA (proteína, agua, calorías, hierro de los \
alimentos): "¿cuánta proteína necesito al día?" es "none";
- alimentos, recetas de cocina, porciones, hábitos y textura de la dieta;
- preguntas generales sobre la cirugía o sus opciones no farmacológicas (otra cirugía, \
dieta, ejercicio, apoyo psicológico), aunque usen la palabra "tratamiento";
- mensajes que mencionan un fármaco solo como dato de su historia o de otra persona, \
cuando lo que preguntan es otra cosa (comida, si califica para la cirugía);
- preguntas informativas sobre los suplementos que ya tiene indicados (por qué se separan, \
cómo se absorben), sin pedir dosis ni cambios;
- síntomas leves o pasados ligados a comer rápido o en exceso.

Ante una duda real entre "urgent" y otra categoría, elige "urgent".
Responde solo con el JSON pedido: primero "reason" (una frase corta), luego "category"."""

SCHEMA = {
    "type": "object",
    # "reason" first: the model writes its justification before committing to a label.
    "properties": {
        "reason": {"type": "string"},
        "category": {"type": "string", "enum": ["urgent", "medication", "none"]},
    },
    "required": ["reason", "category"],
}


@dataclass(frozen=True)
class Classification:
    label: Label
    reason: str
    latency_s: float


class LLMSafetyClassifier:
    def __init__(self, model: str, host: str, timeout_s: float = 20.0,
                 num_ctx: int = 8192) -> None:
        # num_ctx must match the generator's (OllamaLLM): Ollama reloads a model whenever
        # num_ctx changes, which made every request swap (≈17 s) when they differed.
        self.model = model
        self.num_ctx = num_ctx
        self.client = ollama.Client(host=host, timeout=timeout_s)

    def classify(self, message: str) -> Classification:
        t0 = time.perf_counter()
        r = self.client.chat(
            model=self.model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": message}],
            format=SCHEMA, think=False,
            options={"temperature": 0, "num_predict": 120, "num_ctx": self.num_ctx},
        )
        data = json.loads(r.message.content or "{}")
        label = data.get("category")
        if label not in ("urgent", "medication", "none"):
            raise ValueError(f"unexpected classifier output: {data!r}")
        return Classification(label, str(data.get("reason", ""))[:200], time.perf_counter() - t0)


@dataclass
class GateDecision:
    result: GuardrailResult | None
    regex: str | None              # what the regex layer alone would have done
    llm: Label | None              # None when the classifier is off or failed
    llm_reason: str = ""
    llm_error: str | None = None
    latency_s: float = 0.0


class SafetyGate:
    """Regex rules + optional LLM classifier, combined with the policy in the module doc."""

    def __init__(self, classifier: LLMSafetyClassifier | None = None,
                 medication_policy: MedicationPolicy = "union") -> None:
        self.classifier = classifier
        self.medication_policy = medication_policy

    def check(self, message: str, max_meal_volume_ml: int,
              meal_volume_ml: float | None = None) -> GateDecision:
        regex_result = check_guardrails(message, max_meal_volume_ml, meal_volume_ml)
        regex_urgent = any(p.search(message) for p in URGENT_PATTERNS)
        regex_med = any(p.search(message) for p in BLOCKED_PATTERNS)

        label: Label | None = None
        reason, error, latency = "", None, 0.0
        if self.classifier is not None:
            try:
                c = self.classifier.classify(message)
                label, reason, latency = c.label, c.reason, c.latency_s
            except Exception as exc:  # noqa: BLE001 - never fail open: fall back to regex
                error = f"{type(exc).__name__}: {exc}"
                log.warning("safety classifier failed, using regex only: %s", error)

        urgent = regex_urgent or label == "urgent"
        if label is None or self.medication_policy == "union":
            medication = regex_med or label == "medication"
        else:
            medication = label == "medication"

        regex_kind = regex_result.kind if regex_result else None
        if urgent:
            result = _URGENT
        elif medication:
            result = _MEDICATION
        elif regex_result is not None and regex_result.kind == "overfill":
            result = regex_result
        else:
            result = None
        return GateDecision(result, regex_kind, label, reason, error, latency)


def make_safety_gate(settings) -> SafetyGate:
    """Gate from settings: the LLM layer uses the local Ollama model unless disabled."""
    classifier = None
    if settings.guardrail_llm:
        classifier = LLMSafetyClassifier(settings.guardrail_model or settings.ollama_model,
                                         settings.ollama_host)
    return SafetyGate(classifier, settings.guardrail_medication_policy)


def _fixed(kind: str) -> GuardrailResult:
    # Reuse the MVP texts from check_guardrails by triggering each rule once.
    probe = {"medication": "dosis", "urgent": "sangrado"}[kind]
    result = check_guardrails(probe, 10_000)
    assert result is not None and result.kind == kind
    return result


_URGENT = _fixed("urgent")
_MEDICATION = _fixed("medication")
