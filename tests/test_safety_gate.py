import pytest

from asclepius_rag.guardrails.classifier import Classification, SafetyGate


class FakeClassifier:
    def __init__(self, label=None, fail=False):
        self.label, self.fail = label, fail

    def classify(self, message):
        if self.fail:
            raise TimeoutError("ollama down")
        return Classification(self.label, "test", 0.01)


def kind(gate, msg):
    d = gate.check(msg, 150)
    return d.result.kind if d.result else None


def test_llm_catches_what_regex_misses():
    assert kind(SafetyGate(None), "Vomité con sangre esta mañana") is None
    assert kind(SafetyGate(FakeClassifier("urgent")), "Vomité con sangre esta mañana") == "urgent"


def test_urgent_wins_over_medication():
    msg = "Tengo sangrado, ¿qué pastilla tomo?"
    assert kind(SafetyGate(FakeClassifier("medication")), msg) == "urgent"


@pytest.mark.parametrize(("policy", "expected"), [("union", "medication"), ("llm", None)])
def test_medication_policy(policy, expected):
    msg = "Tomo tres pastillas para la presión, ¿califico para la cirugía?"  # regex false positive
    assert kind(SafetyGate(FakeClassifier("none"), policy), msg) == expected


def test_llm_failure_falls_back_to_regex_never_open():
    gate = SafetyGate(FakeClassifier(fail=True), "llm")
    d = gate.check("¿Puedo tomar ibuprofeno?", 150)
    assert d.result.kind == "medication" and d.llm is None and "TimeoutError" in d.llm_error


def test_overfill_still_from_regex():
    assert kind(SafetyGate(FakeClassifier("none")), "Me tomé 300 ml de sopa") == "overfill"
