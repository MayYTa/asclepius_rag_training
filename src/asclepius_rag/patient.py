"""Patient context used to personalise answers (ported from the MVP's lib/clinical.ts)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# (upper bound in days since surgery, title, description); same cut-offs as the MVP.
PHASES: list[tuple[int | None, str, str]] = [
    (14, "Fase 1 · Líquida clara / completa",
     "Prioriza sorbos pequeños frecuentes y tolerancia gástrica estricta."),
    (30, "Fase 2 · Purés y papillas",
     "Texturas homogéneas ricas en proteína y separación estricta de líquidos."),
    (61, "Fase 3 · Textura blanda",
     "Alimentos suaves fáciles de triturar con tenedor y masticación lenta."),
    (153, "Fase 4 · Transición a sólidos suaves",
     "Incorporación gradual de sólidos bien cocidos según prescripción."),
    (None, "Fase 5 · Alimentación regular adaptada",
     "Consolidación de hábitos, control de volumen y soporte educativo con Asistente Nutri."),
]


@dataclass(frozen=True)
class Phase:
    title: str
    description: str


def recovery_phase(days_since_surgery: int | None) -> Phase | None:
    if days_since_surgery is None:
        return None
    for limit, title, description in PHASES:
        if limit is None or days_since_surgery < limit:
            return Phase(title, description)
    raise AssertionError("unreachable")


@dataclass
class PatientProfile:
    days_since_surgery: int | None = None
    technique: str | None = None  # e.g. "manga gástrica", "bypass en Y de Roux"
    daily_protein_g: int = 60
    daily_water_ml: int = 1800
    max_meal_volume_ml: int = 150

    @classmethod
    def from_surgery_date(cls, surgery_date: date, today: date | None = None, **kw) -> PatientProfile:
        days = max(0, ((today or date.today()) - surgery_date).days)
        return cls(days_since_surgery=days, **kw)

    @property
    def phase(self) -> Phase | None:
        return recovery_phase(self.days_since_surgery)

    def summary(self) -> str:
        """One-line clinical profile for the prompt (same fields as the MVP)."""
        parts = []
        if self.phase:
            parts.append(f"Fase actual: {self.phase.title}")
        if self.technique:
            parts.append(f"Técnica: {self.technique}")
        parts.append(
            f"Metas diarias: {self.daily_protein_g} g proteína, {self.daily_water_ml} ml agua, "
            f"máximo {self.max_meal_volume_ml} ml por ingesta"
        )
        return " | ".join(parts)
