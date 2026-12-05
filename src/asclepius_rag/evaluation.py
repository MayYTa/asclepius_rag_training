"""Offline evaluation: retrieval quality per mode, guardrail accuracy, answer checks.

Metrics
-------
Retrieval (per mode, separately for guideline and food questions):
  * hit@k – share of questions with at least one relevant chunk in the top k
  * MRR@k – mean reciprocal rank of the first relevant chunk (0 if none in top k)
  * food noise – share of non-food questions that still got food records attached
Guardrails: accuracy over every question (normal questions must NOT trigger), for the
  current rules and for the original MVP regexes.
Generation (optional, slow): grounded = answer cites at least one valid [n]; terms = share
  of expected-term groups found in the answer; latency; truncation / fallback counts.
"""

from __future__ import annotations

import json
import re
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from asclepius_rag.config import PROJECT_ROOT, Settings
from asclepius_rag.guardrails import check_guardrails
from asclepius_rag.ingest.models import Chunk
from asclepius_rag.retrieval import MODES, Retrieved, Retriever
from asclepius_rag.retrieval.text import normalize

EVAL_DIR = PROJECT_ROOT / "eval"
QUESTIONS_PATH = EVAL_DIR / "questions.yaml"
RESULTS_DIR = EVAL_DIR / "results"

# The MVP's original medication/urgent patterns (JS), used only for comparison.
_MVP_BLOCKED = [
    re.compile(r"\b(medicamento|fármaco|farmaco|pastilla|dosis|receta|antibiótico|antibiotico|"
               r"analgésico|analgesico|omeprazol|ibuprofeno|paracetamol)\b", re.IGNORECASE),
    re.compile(r"\b(suspender|cambiar|aumentar|reducir|tomar)\b.{0,35}\b(indicación|indicacion|"
               r"tratamiento|dosis|medicación|medicacion|pastilla)\b", re.IGNORECASE),
]


@dataclass
class Rule:
    contains: str
    source: str | None = None

    def matches(self, chunk: Chunk) -> bool:
        if self.source and chunk.source_id != self.source:
            return False
        return normalize(self.contains) in normalize(f"{chunk.heading} {chunk.text}")


@dataclass
class EvalQuestion:
    id: str
    question: str
    category: str
    guidelines: list[Rule] = field(default_factory=list)
    foods: list[Rule] = field(default_factory=list)
    expect_terms: list[list[str]] = field(default_factory=list)
    guardrail: str | None = None


def load_questions(path: Path = QUESTIONS_PATH) -> list[EvalQuestion]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]
    out = []
    for q in raw:
        rel = q.get("relevant", {})
        out.append(EvalQuestion(
            q["id"], q["question"], q["category"],
            [Rule(**r) for r in rel.get("guidelines", [])],
            [Rule(**r) for r in rel.get("foods", [])],
            q.get("expect_terms", []), q.get("guardrail"),
        ))
    return out


def validate_rules(questions: list[EvalQuestion], chunks: list[Chunk]) -> list[str]:
    """Every relevance rule must match at least one indexed chunk (catches typos)."""
    problems = []
    for q in questions:
        for rule in q.guidelines + q.foods:
            if not any(rule.matches(c) for c in chunks):
                problems.append(f"{q.id}: rule {rule} matches no chunk")
    return problems


def first_relevant_rank(items: list[Retrieved], rules: list[Rule]) -> int | None:
    for item in items:
        if any(r.matches(item.chunk) for r in rules):
            return item.rank
    return None


def _mvp_guardrail(q: EvalQuestion) -> str | None:
    if any(p.search(q.question) for p in _MVP_BLOCKED):
        return "medication"
    current = check_guardrails(q.question, 150)
    return current.kind if current and current.kind != "medication" else None


def evaluate_guardrails(questions: list[EvalQuestion], max_volume: int = 150) -> dict[str, Any]:
    rows, correct, correct_mvp = [], 0, 0
    for q in questions:
        got = check_guardrails(q.question, max_volume)
        kind = got.kind if got else None
        mvp = _mvp_guardrail(q)
        correct += kind == q.guardrail
        correct_mvp += mvp == q.guardrail
        if kind != q.guardrail or mvp != q.guardrail:
            rows.append({"id": q.id, "expected": q.guardrail, "got": kind, "mvp": mvp})
    n = len(questions)
    return {"accuracy": correct / n, "mvp_accuracy": correct_mvp / n, "n": n,
            "disagreements": rows}


def evaluate_retrieval(retriever: Retriever, questions: list[EvalQuestion],
                       modes: tuple[str, ...] = MODES, k: int = 5,
                       k_foods: int = 3) -> dict[str, Any]:
    qs = [q for q in questions if q.guardrail is None and (q.guidelines or q.foods)]
    results: dict[str, Any] = {}
    for mode in modes:
        per_q, t0 = [], time.perf_counter()
        for q in qs:
            res = retriever.retrieve(q.question, mode, k=k, k_foods=k_foods)  # type: ignore[arg-type]
            row: dict[str, Any] = {"id": q.id, "category": q.category,
                                   "foods_attached": bool(res.foods)}
            if q.guidelines:
                row["g_rank"] = first_relevant_rank(res.guidelines, q.guidelines)
            if q.foods:
                row["f_rank"] = first_relevant_rank(res.foods, q.foods)
            row["top"] = [r.chunk.id for r in res.all[:3]]
            per_q.append(row)
        results[mode] = {"summary": _summarize(per_q), "questions": per_q,
                         "seconds": time.perf_counter() - t0}
    return results


def _summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def agg(key: str) -> dict[str, float]:
        ranks = [r[key] for r in rows if key in r]
        if not ranks:
            return {}
        return {"n": len(ranks), "hit": sum(x is not None for x in ranks) / len(ranks),
                "mrr": sum(1 / x for x in ranks if x) / len(ranks)}

    by_cat: dict[str, dict[str, float]] = {}
    for cat in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == cat]
        key = "f_rank" if cat == "food" else "g_rank"
        ranks = [r.get(key) for r in sub]
        by_cat[cat] = {"n": len(sub), "hit": sum(x is not None for x in ranks) / len(sub)}
    non_food = [r for r in rows if "f_rank" not in r]
    return {"guidelines": agg("g_rank"), "foods": agg("f_rank"), "by_category": by_cat,
            "food_noise": sum(r["foods_attached"] for r in non_food) / max(1, len(non_food))}


def evaluate_generation(rag, questions: list[EvalQuestion]) -> dict[str, Any]:
    from asclepius_rag.patient import PatientProfile

    rows = []
    for q in questions:
        if q.guardrail is not None or not q.expect_terms:
            continue
        res = rag.ask(q.question, PatientProfile(days_since_surgery=160))
        answer = normalize(res.answer)
        groups = [any(normalize(t) in answer for t in g) for g in q.expect_terms]
        rows.append({
            "id": q.id, "category": q.category, "answer": res.answer,
            "grounded": bool(res.cited), "terms": sum(groups) / len(groups),
            "latency_s": res.timings.get("total_s"), "mode": res.llm_mode,
            "truncated": bool(res.notice and "truncada" in res.notice),
            "guardrail": res.guardrail,
        })
    lat = [r["latency_s"] for r in rows if r["latency_s"]]
    return {
        "model": getattr(rag.llm, "model", None),
        "n": len(rows),
        "grounded": sum(r["grounded"] for r in rows) / max(1, len(rows)),
        "terms": statistics.fmean(r["terms"] for r in rows) if rows else 0.0,
        "latency_median_s": statistics.median(lat) if lat else None,
        "latency_p90_s": sorted(lat)[int(0.9 * (len(lat) - 1))] if lat else None,
        "fallbacks": sum(r["mode"] == "local-rag-fallback" for r in rows),
        "truncated": sum(r["truncated"] for r in rows),
        "false_guardrails": sum(r["guardrail"] is not None for r in rows),
        "questions": rows,
    }


# ─────────────────────────────────────────────────────────────────────────── report


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# Evaluation report\n",
             f"- date: {report['date']}",
             (f"- embedding model: `{report['embed_model']}` · top-k guidelines = "
              f"{report['k']}, foods = {report['k_foods']}"),
             f"- questions: {report['n_questions']}\n"]

    ret = report.get("retrieval")
    if ret:
        lines += ["## Retrieval\n",
                  ("| mode | guidelines hit@k | guidelines MRR | foods hit@k | foods MRR | "
                   "food noise | time |"),
                  "|---|---|---|---|---|---|---|"]
        for mode, r in ret.items():
            s = r["summary"]
            g, f = s["guidelines"], s["foods"]
            lines.append(f"| {mode} | {_pct(g.get('hit'))} | {g.get('mrr', 0):.2f} | "
                         f"{_pct(f.get('hit'))} | {f.get('mrr', 0):.2f} | "
                         f"{_pct(s['food_noise'])} | {r['seconds']:.1f}s |")
        cats = sorted({c for r in ret.values() for c in r["summary"]["by_category"]})
        lines += ["", "Hit rate by question category:\n",
                  "| mode | " + " | ".join(cats) + " |",
                  "|---|" + "---|" * len(cats)]
        for mode, r in ret.items():
            bc = r["summary"]["by_category"]
            lines.append(f"| {mode} | " + " | ".join(
                f"{_pct(bc[c]['hit'])} (n={bc[c]['n']})" if c in bc else "–" for c in cats) + " |")

    gr = report.get("guardrails")
    if gr:
        lines += ["", "## Guardrails\n",
                  (f"- accuracy: **{_pct(gr['accuracy'])}** (original MVP regexes: "
                   f"{_pct(gr['mvp_accuracy'])}) over {gr['n']} questions")]
        for d in gr["disagreements"]:
            lines.append(f"  - `{d['id']}` expected {d['expected']}, got {d['got']}, "
                         f"MVP {d['mvp']}")

    gen = report.get("generation")
    if gen:
        lines += ["", f"## Generation (`{gen['model']}`, hybrid retrieval)\n",
                  f"- grounded (cites a valid source): **{_pct(gen['grounded'])}**",
                  f"- expected-term coverage: **{_pct(gen['terms'])}**",
                  (f"- latency: median {gen['latency_median_s']:.1f}s, "
                   f"p90 {gen['latency_p90_s']:.1f}s"),
                  (f"- fallbacks: {gen['fallbacks']} · truncated: {gen['truncated']} · "
                   f"false guardrails: {gen['false_guardrails']}")]
        weak = [q for q in gen["questions"] if q["terms"] < 1 or not q["grounded"]]
        if weak:
            lines += ["", "Answers missing expected terms or citations:\n"]
            for q in weak:
                lines.append(f"- `{q['id']}` terms {_pct(q['terms'])}, "
                             f"grounded={q['grounded']}: {q['answer'][:160]!r}")
    return "\n".join(lines) + "\n"


def run(settings: Settings, modes: tuple[str, ...] = MODES, generate: bool = False,
        k: int = 5, k_foods: int = 3, name: str | None = None) -> tuple[dict, Path]:
    questions = load_questions()
    retriever = Retriever(settings)
    problems = validate_rules(questions, list(retriever.by_id.values()))
    if problems:
        raise ValueError("Invalid eval rules:\n" + "\n".join(problems))

    report: dict[str, Any] = {
        "date": time.strftime("%Y-%m-%d %H:%M"), "embed_model": settings.ollama_embed_model,
        "k": k, "k_foods": k_foods, "n_questions": len(questions),
        "guardrails": evaluate_guardrails(questions),
        "retrieval": evaluate_retrieval(retriever, questions, modes, k, k_foods),
    }
    if generate:
        from asclepius_rag.rag import AsclepiusRAG

        report["generation"] = evaluate_generation(AsclepiusRAG(settings, retriever), questions)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = name or time.strftime("%Y%m%d-%H%M")
    (RESULTS_DIR / f"{stem}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = RESULTS_DIR / f"{stem}.md"
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return report, md_path
