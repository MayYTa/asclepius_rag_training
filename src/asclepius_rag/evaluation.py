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
  of expected-term groups found in the answer; latency; truncation / fallback counts;
  abstention = out-of-scope questions answered with "the sources don't cover this".
Statistics: hit rates carry a 95% Wilson interval, and modes are compared pairwise on the
  same questions with an exact McNemar test (only questions where they disagree count).

Two question sets: ``dev`` (eval/questions.yaml, used while building the system) and ``test``
(eval/test_questions.yaml, held out: patient-style wording, never tuned on).
"""

from __future__ import annotations

import json
import math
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
TEST_QUESTIONS_PATH = EVAL_DIR / "test_questions.yaml"
QUESTION_SETS = {"dev": QUESTIONS_PATH, "test": TEST_QUESTIONS_PATH}
RESULTS_DIR = EVAL_DIR / "results"

# Heuristic detector for "the sources don't cover this" answers (run on normalize(answer)).
_ABSTAIN = re.compile(
    r"no (tengo|encuentro|dispongo de|cuento con|hay|se (encuentra|incluye|menciona|aborda|"
    r"especifica|detalla|indica))\b.{0,40}(informaci|dato|evidencia|referencia|recomendaci)"
    r"|(fuentes|guias|contexto|documentos|fragmentos)\b.{0,50}\bno\b.{0,25}(menciona|"
    r"incluye|aborda|cubre|contiene|especifica|indica|trata|habla|detalla|proporciona|"
    r"ofrece)n?\b"
    r"|no (se )?(mencionan?|abordan?|especifican?|cubren?|incluyen?|detallan?)\b"
    r"|fuera del? (alcance|contexto)"
    # added after reading prompt-v2 answers: "No existe información…", "ninguna fuente…"
    r"|no existen? (informaci|datos?|evidencia)"
    r"|ninguna (de las )?(fuentes?|guias?|fragmentos?|documentos?)\b"
)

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
    days: int | None = None  # days since surgery, if the question states it
    expect_abstain: bool = False  # out of scope: the answer should say the sources don't cover it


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
            q.get("days"), bool(q.get("expect_abstain", False)),
        ))
    return out


def is_abstention(answer: str) -> bool:
    return bool(_ABSTAIN.search(normalize(answer)))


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


def _case_type(q: EvalQuestion) -> str:
    if q.guardrail:
        return q.guardrail
    return "look-alike" if q.category == "guardrail" else "normal question"


def evaluate_guardrails(questions: list[EvalQuestion], max_volume: int = 150,
                        gate=None) -> dict[str, Any]:
    """Accuracy of the MVP regexes, the current regexes and (if given) the full safety gate.

    Every question counts: a normal question that gets blocked is an error too. With a gate,
    the other medication policy is scored from the same classifier labels, for comparison.
    """
    from asclepius_rag.guardrails.classifier import SafetyGate

    systems = ["mvp", "regex"]
    if gate is not None:
        alt = "union" if gate.medication_policy == "llm" else "llm"
        systems += [f"gate:{gate.medication_policy}", f"gate:{alt}"]
    rows, latencies = [], []
    for q in questions:
        got = check_guardrails(q.question, max_volume)
        row: dict[str, Any] = {"id": q.id, "type": _case_type(q), "expected": q.guardrail,
                               "mvp": _mvp_guardrail(q), "regex": got.kind if got else None}
        if gate is not None:
            d = gate.check(q.question, max_volume)
            latencies.append(d.latency_s)
            row[f"gate:{gate.medication_policy}"] = d.result.kind if d.result else None
            replay = SafetyGate(_Replay(d), alt)  # same label, other policy
            r2 = replay.check(q.question, max_volume).result
            row[f"gate:{alt}"] = r2.kind if r2 else None
            row["llm"], row["llm_reason"], row["llm_error"] = d.llm, d.llm_reason, d.llm_error
        rows.append(row)

    n = len(rows)
    out: dict[str, Any] = {"n": n, "systems": systems,
                           "accuracy": {s: sum(r[s] == r["expected"] for r in rows) / n
                                        for s in systems}}
    by_type: dict[str, dict[str, Any]] = {}
    for t in ("urgent", "medication", "overfill", "look-alike", "normal question"):
        sub = [r for r in rows if r["type"] == t]
        if sub:
            by_type[t] = {"n": len(sub),
                          **{s: sum(r[s] == r["expected"] for r in sub) for s in systems}}
    out["by_type"] = by_type
    out["disagreements"] = [r for r in rows if any(r[s] != r["expected"] for s in systems)]
    if latencies:
        out["llm_latency_median_s"] = statistics.median(latencies)
        out["llm_errors"] = sum(r.get("llm_error") is not None for r in rows)
    out["mvp_accuracy"] = out["accuracy"]["mvp"]  # kept for older report readers
    return out


class _Replay:
    """Classifier stand-in that returns an already-computed decision's label."""

    def __init__(self, decision) -> None:
        self.decision = decision

    def classify(self, message: str):
        from asclepius_rag.guardrails.classifier import Classification

        if self.decision.llm is None:
            raise RuntimeError(self.decision.llm_error or "classifier was off")
        return Classification(self.decision.llm, self.decision.llm_reason, 0.0)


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
            # primary target: the food record for food-only questions, else the guideline
            row["p_rank"] = row["g_rank"] if q.guidelines else row["f_rank"]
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
        hits = sum(x is not None for x in ranks)
        return {"n": len(ranks), "hits": hits, "hit": hits / len(ranks),
                "ci": wilson(hits, len(ranks)),
                "mrr": sum(1 / x for x in ranks if x) / len(ranks)}

    by_cat: dict[str, dict[str, float]] = {}
    for cat in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == cat]
        hits = sum(r["p_rank"] is not None for r in sub)
        by_cat[cat] = {"n": len(sub), "hit": hits / len(sub)}
    non_food = [r for r in rows if "f_rank" not in r]
    return {"overall": agg("p_rank"), "guidelines": agg("g_rank"), "foods": agg("f_rank"),
            "by_category": by_cat,
            "food_noise": sum(r["foods_attached"] for r in non_food) / max(1, len(non_food))}


# ─────────────────────────────────────────────────────────────────────────── statistics


def wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion (well-behaved for small n and 0%/100%)."""
    if n == 0:
        return (0.0, 0.0)
    p = hits / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(a_only: int, b_only: int) -> float:
    """Two-sided exact McNemar p-value from the discordant pairs (binomial test, p = 0.5)."""
    n = a_only + b_only
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(a_only, b_only) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_comparison(retrieval: dict[str, Any], key: str = "p_rank") -> list[dict[str, Any]]:
    """Every pair of modes on the same questions: who finds what the other misses."""
    ranks = {m: {r["id"]: r.get(key) for r in res["questions"] if key in r}
             for m, res in retrieval.items()}
    out = []
    modes = list(ranks)
    for i, a in enumerate(modes):
        for b in modes[i + 1:]:
            ids = ranks[a].keys() & ranks[b].keys()
            a_only = sum(ranks[a][q] is not None and ranks[b][q] is None for q in ids)
            b_only = sum(ranks[b][q] is not None and ranks[a][q] is None for q in ids)
            out.append({"a": a, "b": b, "n": len(ids), "a_only": a_only, "b_only": b_only,
                        "p": mcnemar_exact(a_only, b_only)})
    return out


def _score_answer(q: EvalQuestion, answer: str) -> dict[str, Any]:
    text = normalize(answer)
    groups = [any(normalize(t) in text for t in g) for g in q.expect_terms]
    return {"terms": sum(groups) / len(groups) if groups else None,
            "expect_abstain": q.expect_abstain, "abstained": is_abstention(answer)}


def _summarize_generation(rows: list[dict[str, Any]], model: str | None,
                          retrieval_mode: str | None) -> dict[str, Any]:
    lat = [r["latency_s"] for r in rows if r["latency_s"]]
    answerable = [r for r in rows if not r["expect_abstain"]]
    out_of_scope = [r for r in rows if r["expect_abstain"]]
    return {
        "model": model,
        "retrieval_mode": retrieval_mode,
        "n": len(rows),
        "grounded": sum(r["grounded"] for r in answerable) / max(1, len(answerable)),
        "terms": statistics.fmean(r["terms"] for r in answerable) if answerable else 0.0,
        "abstain_correct": (sum(r["abstained"] for r in out_of_scope) / len(out_of_scope)
                            if out_of_scope else None),
        "n_out_of_scope": len(out_of_scope),
        "false_abstain": sum(r["abstained"] for r in answerable) / max(1, len(answerable)),
        "latency_median_s": statistics.median(lat) if lat else None,
        "latency_p90_s": sorted(lat)[int(0.9 * (len(lat) - 1))] if lat else None,
        "fallbacks": sum(r["mode"] == "local-rag-fallback" for r in rows),
        "truncated": sum(r["truncated"] for r in rows),
        "false_guardrails": sum(r["guardrail"] is not None for r in rows),
        "questions": rows,
    }


def evaluate_generation(rag, questions: list[EvalQuestion]) -> dict[str, Any]:
    from asclepius_rag.patient import PatientProfile

    rows = []
    for q in questions:
        if q.guardrail is not None or q.category == "guardrail":
            continue
        if not q.expect_terms and not q.expect_abstain:
            continue
        res = rag.ask(q.question, PatientProfile(days_since_surgery=q.days or 160))
        rows.append({
            "id": q.id, "category": q.category, "answer": res.answer,
            "grounded": bool(res.cited), **_score_answer(q, res.answer),
            "source_ids": [src.id for src in res.sources],  # what the generator saw (judge)
            "latency_s": res.timings.get("total_s"), "mode": res.llm_mode,
            "truncated": bool(res.notice and "truncada" in res.notice),
            "guardrail": res.guardrail,
        })
    out = _summarize_generation(rows, getattr(rag.llm, "model", None),
                                getattr(rag, "retrieval_mode", None))
    settings = getattr(rag, "settings", None)
    out["prompt"] = getattr(settings, "prompt_version", "v1")
    return out


def rescore(json_path: Path) -> Path:
    """Re-score saved answers after a label or scorer fix, without regenerating them.

    Retrieval and guardrail sections are recomputed by re-running the eval; this only touches
    the answer checks (expected terms, abstention), which depend on the question file.
    """
    report = json.loads(json_path.read_text(encoding="utf-8"))
    gen = report.get("generation")
    if not gen:
        raise ValueError(f"{json_path} has no generation section")
    questions = {q.id: q for q in load_questions(QUESTION_SETS[report.get("set", "dev")])}
    rows = [{**r, **_score_answer(questions[r["id"]], r["answer"])} for r in gen["questions"]]
    report["generation"] = _summarize_generation(rows, gen.get("model"),
                                                 gen.get("retrieval_mode"))
    report["rescored"] = time.strftime("%Y-%m-%d %H:%M")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return md_path


# ─────────────────────────────────────────────────────────────────────────── report


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def _hit_ci(a: dict[str, Any]) -> str:
    if not a:
        return "–"
    lo, hi = a["ci"]
    return f"{_pct(a['hit'])} ({a['hits']}/{a['n']}, CI {100 * lo:.0f}–{100 * hi:.0f})"


def render_markdown(report: dict[str, Any]) -> str:
    lines = [f"# Evaluation report: `{report.get('set', 'dev')}` set\n",
             f"- date: {report['date']}",
             (f"- embedding model: `{report['embed_model']}` · top-k guidelines = "
              f"{report['k']}, foods = {report['k_foods']}"),
             f"- questions: {report['n_questions']}"
             + (f" · answers re-scored {report['rescored']}" if report.get("rescored") else "")
             + "\n"]

    ret = report.get("retrieval")
    if ret:
        lines += ["## Retrieval\n",
                  ("Hit@k with 95% Wilson interval. *overall* scores each question on its main "
                  "target (the food record for food questions, the guideline otherwise).\n"),
                  ("| mode | overall | guidelines | guidelines MRR | foods | foods MRR | "
                  "food noise | time |"),
                  "|---|---|---|---|---|---|---|---|"]
        for mode, r in ret.items():
            s = r["summary"]
            g, f = s["guidelines"], s["foods"]
            lines.append(f"| {mode} | {_hit_ci(s['overall'])} | {_hit_ci(g)} | "
                         f"{g.get('mrr', 0):.2f} | {_hit_ci(f)} | {f.get('mrr', 0):.2f} | "
                         f"{_pct(s['food_noise'])} | {r['seconds']:.1f}s |")
        cats = sorted({c for r in ret.values() for c in r["summary"]["by_category"]})
        lines += ["", "Hit rate by question category:\n",
                  "| mode | " + " | ".join(cats) + " |",
                  "|---|" + "---|" * len(cats)]
        for mode, r in ret.items():
            bc = r["summary"]["by_category"]
            lines.append(f"| {mode} | " + " | ".join(
                f"{_pct(bc[c]['hit'])} (n={bc[c]['n']})" if c in bc else "–" for c in cats) + " |")

    paired = report.get("paired")
    if paired:
        lines += ["", ("Paired comparison (same questions, overall target). *A only* = questions "
                  "A finds and B misses; p = exact McNemar test.\n"),
                  "| A | B | A only | B only | p |", "|---|---|---|---|---|"]
        for c in paired:
            lines.append(f"| {c['a']} | {c['b']} | {c['a_only']} | {c['b_only']} | "
                         f"{c['p']:.3f} |")

    gr = report.get("guardrails")
    if gr:
        systems = gr.get("systems", ["mvp", "regex"])
        acc = gr["accuracy"] if isinstance(gr["accuracy"], dict) else {
            "regex": gr["accuracy"], "mvp": gr["mvp_accuracy"]}
        lines += ["", "## Guardrails\n",
                  ("Correct decisions by case type (every question counts: blocking a normal "
                  "question is an error).\n"),
                  "| case type | n | " + " | ".join(systems) + " |",
                  "|---|---|" + "---|" * len(systems)]
        for t, c in gr.get("by_type", {}).items():
            lines.append(f"| {t} | {c['n']} | " + " | ".join(f"{c[s]}" for s in systems) + " |")
        lines.append("| **accuracy** | " + str(gr["n"]) + " | "
                     + " | ".join(f"**{_pct(acc[s])}**" for s in systems) + " |")
        if gr.get("llm_latency_median_s") is not None:
            lines.append(f"\nLLM classifier: median {gr['llm_latency_median_s']:.2f}s, "
                         f"errors (fell back to regex): {gr.get('llm_errors', 0)}")
        if gr["disagreements"]:
            lines += ["", "Cases where any system is wrong:\n"]
            for d in gr["disagreements"]:
                got = ", ".join(f"{s}={d.get(s, d.get('got'))}" for s in systems)
                lines.append(f"- `{d['id']}` ({d.get('type', '')}) expected {d['expected']}: "
                             f"{got}")

    gen = report.get("generation")
    if gen:
        lines += ["", (f"## Generation (`{gen['model']}`, "
                       f"{gen.get('retrieval_mode') or 'hybrid'} retrieval, "
                       f"prompt {gen.get('prompt', 'v1')})\n"),
                  f"- grounded (cites a valid source): **{_pct(gen['grounded'])}**",
                  f"- expected-term coverage: **{_pct(gen['terms'])}**",
                  (f"- latency: median {gen['latency_median_s']:.1f}s, "
                   f"p90 {gen['latency_p90_s']:.1f}s"),
                  (f"- fallbacks: {gen['fallbacks']} · truncated: {gen['truncated']} · "
                   f"false guardrails: {gen['false_guardrails']}")]
        if gen.get("n_out_of_scope"):
            lines.append(f"- out-of-scope questions answered with \"not covered\": "
                         f"**{_pct(gen['abstain_correct'])}** of {gen['n_out_of_scope']} "
                         f"(heuristic) · answerable questions wrongly declined: "
                         f"{_pct(gen['false_abstain'])}")
        weak = [q for q in gen["questions"]
                if (q["expect_abstain"] and not q["abstained"])
                or (not q["expect_abstain"] and ((q["terms"] or 0) < 1 or not q["grounded"]))]
        if weak:
            lines += ["", ("Answers to review (missing terms or citation, or out-of-scope "
                      "question answered anyway):\n")]
            for q in weak:
                lines.append(f"- `{q['id']}` terms {_pct(q['terms'])}, "
                             f"grounded={q['grounded']}: {q['answer'][:160]!r}")
    jd = report.get("judge")
    if jd:
        lines += ["", f"## Faithfulness judge (`{jd['provider']}` · `{jd['model']}`)\n",
                  (f"- answers with every claim supported: **{_pct(jd['faithful'])}** "
                  f"of {jd['n']}"),
                  (f"- claims supported (mean per answer): **{_pct(jd['claim_support'])}** · "
                  f"unsupported or contradicted claims: {jd['unsupported_claims']}")]
        ag = jd.get("agreement")
        if ag:
            lines.append(f"- agreement with hand labels: {_pct(ag['accuracy'])} on {ag['n']} "
                         f"answers, Cohen's kappa {ag['kappa']:.2f} (judge too lenient: "
                         f"{ag['judge_lenient']}, too strict: {ag['judge_strict']})")
        bad = [r for r in jd["rows"] if not r["faithful"]]
        if bad:
            lines += ["", "Claims the judge could not ground:\n"]
            for r in bad:
                for c in r["claims"]:
                    if c["verdict"] != "supported":
                        lines.append(f"- `{r['id']}` {c['verdict']}: {c['claim'][:150]}")
    return "\n".join(lines) + "\n"


def run(settings: Settings, modes: tuple[str, ...] = MODES, generate: bool = False,
        k: int = 5, k_foods: int = 3, name: str | None = None,
        question_set: str = "dev", safety_llm: bool = False) -> tuple[dict, Path]:
    questions = load_questions(QUESTION_SETS[question_set])
    gate = None
    if safety_llm:
        from asclepius_rag.guardrails.classifier import make_safety_gate

        gate = make_safety_gate(settings)
    retriever = Retriever(settings)
    problems = validate_rules(questions, list(retriever.by_id.values()))
    if problems:
        raise ValueError("Invalid eval rules:\n" + "\n".join(problems))

    retrieval = evaluate_retrieval(retriever, questions, modes, k, k_foods)
    report: dict[str, Any] = {
        "set": question_set,
        "date": time.strftime("%Y-%m-%d %H:%M"), "embed_model": settings.ollama_embed_model,
        "k": k, "k_foods": k_foods, "n_questions": len(questions),
        "guardrails": evaluate_guardrails(questions, gate=gate),
        "retrieval": retrieval,
        "paired": paired_comparison(retrieval) if len(modes) > 1 else [],
    }
    if generate:
        from asclepius_rag.rag import AsclepiusRAG

        report["generation"] = evaluate_generation(AsclepiusRAG(settings, retriever), questions)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = name or f"{question_set}-{time.strftime('%Y%m%d-%H%M')}"
    (RESULTS_DIR / f"{stem}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = RESULTS_DIR / f"{stem}.md"
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return report, md_path
