"""Prompt construction."""

from __future__ import annotations

from collections.abc import Sequence

from asclepius_rag.patient import PatientProfile
from asclepius_rag.retrieval import Retrieved

# Verbatim system prompt of the MVP (Groq gpt-oss-120b)...
MVP_SYSTEM_PROMPT = (
    "Eres Asistente Nutri de Asclepius, asistente educativo de nutrición bariátrica en Perú. "
    "Responde en español claro y breve, priorizando preparaciones limeñas seguras. Usa "
    "exclusivamente el contexto clínico proporcionado. Nunca prescribas fármacos, modifiques "
    "dosis ni sustituyas al equipo médico. Recuerda siempre porciones pequeñas, masticación "
    "lenta y separar líquidos 30 minutos de las comidas. Cita las fuentes como [1], [2]."
)

# ...plus rules that the new corpus needs (English sources, per-100 g tables) and that keep
# a small local model from inventing facts when the context does not cover the question.
EXTRA_RULES = """
Reglas adicionales:
- Algunas fuentes están en inglés: tradúcelas, pero responde siempre en español.
- Los datos de alimentos de CENAN son por 100 g; si das cantidades para una porción, indica el cálculo.
- Si el contexto no responde la consulta, dilo con claridad y sugiere consultar a su nutricionista o cirujano; no inventes datos.
- Cita solo los fragmentos que realmente usaste, con el número entre corchetes.
- Máximo 6 oraciones o una lista breve."""

SYSTEM_PROMPT = MVP_SYSTEM_PROMPT + "\n" + EXTRA_RULES.strip()


def format_context(items: Sequence[Retrieved]) -> str:
    blocks = []
    for n, item in enumerate(items, start=1):
        c = item.chunk
        label = f"[{n}] {c.organization}"
        if c.heading:
            label += f" — {c.heading}"
        if c.page_start:
            label += f" (p. {c.page_start})"
        blocks.append(f"{label}\n{c.text}")
    return "\n\n".join(blocks)


def build_messages(question: str, contexts: Sequence[Retrieved],
                   patient: PatientProfile | None = None) -> list[dict[str, str]]:
    patient = patient or PatientProfile()
    context = format_context(contexts) or "No hay fragmentos disponibles."
    user = (
        f"PERFIL CLÍNICO:\n{patient.summary()}\n\n"
        f"CONTEXTO CLÍNICO:\n{context}\n\n"
        f"CONSULTA:\n{question}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]
