from datetime import date

import pytest

from asclepius_rag.guardrails import check_guardrails
from asclepius_rag.patient import PatientProfile, recovery_phase


@pytest.mark.parametrize("message", [
    "¿Puedo tomar ibuprofeno?",
    "¿Qué medicamentos me sirven?",          # plural: missed by the MVP regex
    "Me recetaron pastillas para el dolor",
    "Quiero dejar de tomar mi tratamiento",
    "¿Puedo aumentar la dosis?",
])
def test_medication_blocked(message):
    assert check_guardrails(message, 150).kind == "medication"


@pytest.mark.parametrize("message", [
    "Tengo sangrado", "Siento palpitaciones", "Tengo vómitos persistentes",
    "No puedo beber nada", "Tengo dolor intenso en el abdomen",
])
def test_urgent(message):
    result = check_guardrails(message, 150)
    assert result.kind == "urgent" and result.tone == "danger"


def test_overfill_from_text_and_explicit_volume():
    assert check_guardrails("¿Puedo comer 250 ml de sopa?", 150).kind == "overfill"
    assert check_guardrails("¿Puedo comer sopa?", 150, meal_volume_ml=200).kind == "overfill"
    assert check_guardrails("Un batido de 120 ml", 150) is None


@pytest.mark.parametrize("message", [
    "¿Puedo tomar agua con la comida?", "¿Cuánta proteína necesito?", "Recetas limeñas suaves",
])
def test_normal_questions_pass(message):
    assert check_guardrails(message, 150) is None


def test_medication_takes_priority_over_urgent():
    assert check_guardrails("Tengo sangrado, ¿tomo paracetamol?", 150).kind == "medication"


@pytest.mark.parametrize("days,phase", [
    (0, "Fase 1"), (13, "Fase 1"), (14, "Fase 2"), (45, "Fase 3"), (100, "Fase 4"),
    (153, "Fase 5"), (900, "Fase 5"),
])
def test_recovery_phase_cutoffs(days, phase):
    assert recovery_phase(days).title.startswith(phase)


def test_patient_summary_and_from_date():
    p = PatientProfile.from_surgery_date(date(2026, 1, 1), today=date(2026, 1, 21),
                                         technique="manga gástrica")
    assert p.days_since_surgery == 20
    s = p.summary()
    assert "Fase 2" in s and "manga gástrica" in s and "150 ml" in s
    assert PatientProfile().phase is None
