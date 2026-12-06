import pytest

from asclepius_rag.config import PROCESSED_DIR
from asclepius_rag.evaluation import (
    QUESTION_SETS,
    is_abstention,
    load_questions,
    mcnemar_exact,
    paired_comparison,
    validate_rules,
    wilson,
)


def test_wilson_interval_is_sane_at_the_edges():
    lo, hi = wilson(20, 20)
    assert hi == 1.0 and 0.8 < lo < 0.9  # 20/20 is not "certainly 100%"
    lo, hi = wilson(0, 20)
    assert lo == 0.0 and 0.1 < hi < 0.2
    assert wilson(0, 0) == (0.0, 0.0)


def test_mcnemar_exact_matches_binomial():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(3, 3) == 1.0
    assert mcnemar_exact(6, 0) == pytest.approx(2 / 2**6)  # 0.03125
    assert mcnemar_exact(2, 0) == 0.5  # two wins is not evidence


def test_paired_comparison_counts_discordant_questions():
    ret = {
        "a": {"questions": [{"id": "1", "p_rank": 1}, {"id": "2", "p_rank": None},
                            {"id": "3", "p_rank": 2}]},
        "b": {"questions": [{"id": "1", "p_rank": None}, {"id": "2", "p_rank": None},
                            {"id": "3", "p_rank": 1}]},
    }
    [c] = paired_comparison(ret)
    assert (c["a_only"], c["b_only"], c["n"]) == (1, 0, 3)


@pytest.mark.parametrize("answer", [
    "Las fuentes disponibles no mencionan el embarazo después de la cirugía.",
    "No tengo información en las guías sobre cuándo volver a manejar.",
    "Este tema no se aborda en el contexto clínico proporcionado.",
    "No existe información en las fuentes proporcionadas sobre los días de descanso.",
    "No puedo responder porque ninguna fuente del contexto habla de viajes.",
])
def test_abstention_detected(answer):
    assert is_abstention(answer)


def test_normal_answer_is_not_an_abstention():
    assert not is_abstention("Necesitas entre 60 y 80 g de proteína al día [1]. No bebas "
                             "líquidos durante las comidas.")


def test_test_set_shape():
    qs = load_questions(QUESTION_SETS["test"])
    normal = [q for q in qs if q.category != "guardrail"]
    assert len(normal) == 50
    assert len({q.id for q in qs}) == len(qs)
    assert all(q.expect_abstain != bool(q.guidelines or q.foods) for q in normal)
    dev_questions = {q.question for q in load_questions(QUESTION_SETS["dev"])}
    assert not dev_questions & {q.question for q in qs}  # no leakage from dev


@pytest.mark.skipif(not (PROCESSED_DIR / "chunks.jsonl").exists(),
                    reason="needs data/processed/chunks.jsonl (run `asclepius-rag parse`)")
@pytest.mark.parametrize("name", ["dev", "test"])
def test_eval_rules_match_the_index(name):
    from asclepius_rag.ingest.pipeline import read_chunks

    assert validate_rules(load_questions(QUESTION_SETS[name]), read_chunks()) == []


def test_judge_agreement_kappa(tmp_path):
    from asclepius_rag.judge import agreement

    labels = tmp_path / "l.yaml"
    labels.write_text("report: x\nlabels:\n  a: {faithful: true}\n  b: {faithful: true}\n"
                      "  c: {faithful: false}\n  d: {faithful: false}\n", encoding="utf-8")
    report = {"judge": {"rows": [{"id": "a", "faithful": True}, {"id": "b", "faithful": False},
                                 {"id": "c", "faithful": False}, {"id": "d", "faithful": False}]}}
    ag = agreement(report, labels)
    assert ag["accuracy"] == 0.75 and ag["judge_strict"] == 1 and ag["judge_lenient"] == 0
    assert abs(ag["kappa"] - 0.5) < 1e-9
