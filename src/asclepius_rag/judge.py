"""LLM-as-judge for faithfulness: is every clinical claim in an answer backed by its sources?

"Cites a valid source" is 100% for both models because they always cite something, so it
cannot detect invented content. The judge reads the numbered sources the generator saw and
the answer, lists the answer's factual/clinical claims, and labels each one:

* supported    - stated or directly implied by the sources (any source, not only the cited one)
* unsupported  - not in the sources (may be true in general, but not grounded here)
* contradicted - the sources say otherwise

An answer is *faithful* when it has no unsupported or contradicted claims. Generic safety
advice ("consulta a tu nutricionista") and restating the patient profile are not claims.

Bias note: with the default local setup the judge is the same model family as the
generator, which can make it lenient. ``JUDGE_PROVIDER=groq`` uses gpt-oss-120b instead, and
``eval/judge_labels.yaml`` holds hand labels to measure agreement (``asclepius-rag judge
--labels``) before trusting the numbers.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import ollama
import yaml

from asclepius_rag.config import Settings
from asclepius_rag.ingest.models import Chunk

SYSTEM_PROMPT = """\
Eres un revisor clínico que verifica si la respuesta de un asistente está respaldada por \
sus fuentes. Recibirás un PERFIL [P] (datos del paciente y pautas fijas del equipo \
clínico), FUENTES numeradas y una RESPUESTA. El PERFIL [P] cuenta como fuente válida.

1. Extrae las afirmaciones factuales o clínicas de la RESPUESTA (máximo 8): cifras, \
recomendaciones, causas, riesgos, plazos. NO cuentes como afirmación: consejos genéricos de \
consultar al equipo médico, saludos, ni repetir el perfil del paciente (fase, metas).
2. Para cada afirmación decide:
   - "supported": el PERFIL [P] o las FUENTES la dicen o la implican directamente \
(cualquier fuente, aunque la cita sea otra). Los cálculos simples a partir de datos de las fuentes cuentan como \
respaldados.
   - "unsupported": no aparece en las FUENTES (aunque sea cierta en general).
   - "contradicted": las FUENTES dicen lo contrario.
Las fuentes pueden estar en inglés; la respuesta en español. Sé estricto: si dudas, \
"unsupported". Responde solo con el JSON pedido."""

FIXED_RULES = ("porciones pequeñas, masticación lenta y separar líquidos 30 minutos de las "
               "comidas (system prompt del MVP).")

SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "verdict": {"type": "string",
                                "enum": ["supported", "unsupported", "contradicted"]},
                },
                "required": ["claim", "verdict"],
            },
        },
    },
    "required": ["claims"],
}


@dataclass
class Verdict:
    claims: list[dict[str, str]]
    latency_s: float

    @property
    def faithful(self) -> bool:
        return all(c["verdict"] == "supported" for c in self.claims)

    @property
    def support_rate(self) -> float | None:
        if not self.claims:
            return None
        return sum(c["verdict"] == "supported" for c in self.claims) / len(self.claims)


def format_sources(chunks: list[Chunk], max_chars: int = 1500) -> str:
    return "\n\n".join(f"[{n}] {c.embedding_text()[:max_chars]}"
                       for n, c in enumerate(chunks, start=1)) or "(sin fuentes)"


class FaithfulnessJudge:
    def __init__(self, settings: Settings) -> None:
        self.provider = settings.judge_provider
        self.model = settings.judge_model or (
            settings.groq_model if self.provider == "groq" else settings.ollama_model)
        self.settings = settings
        if self.provider == "ollama":
            self.client = ollama.Client(host=settings.ollama_host)

    def judge(self, question: str, answer: str, chunks: list[Chunk],
              profile: str = "") -> Verdict:
        # The judge must see everything the generator saw: the patient profile and the fixed
        # clinical rules of the system prompt are legitimate grounds, not inventions.
        user = (f"PERFIL [P]: {profile or '(sin perfil)'} | Pautas fijas del equipo: "
                f"{FIXED_RULES}\n\nFUENTES:\n{format_sources(chunks)}\n\n"
                f"PREGUNTA DEL PACIENTE: {question}\n\nRESPUESTA:\n{answer}")
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user}]
        t0 = time.perf_counter()
        if self.provider == "groq":
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
                json={"model": self.model, "messages": messages, "temperature": 0,
                      "response_format": {"type": "json_object"}},
                timeout=60,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
        else:
            r = self.client.chat(model=self.model, messages=messages, format=SCHEMA,
                                 think=False,
                                 options={"temperature": 0, "num_predict": 900,
                                          "num_ctx": 8192})
            content = r.message.content or "{}"
        claims = json.loads(content).get("claims", [])
        claims = [c for c in claims if c.get("verdict") in
                  ("supported", "unsupported", "contradicted")]
        return Verdict(claims, time.perf_counter() - t0)


def judge_report(json_path: Path, settings: Settings,
                 chunks_by_id: dict[str, Chunk]) -> dict[str, Any]:
    """Add a ``judge`` section to a saved generation report (needs stored source ids)."""
    report = json.loads(json_path.read_text(encoding="utf-8"))
    rows = report.get("generation", {}).get("questions", [])
    if not rows or "source_ids" not in rows[0]:
        raise ValueError(f"{json_path}: no generation rows with source_ids; re-run "
                         "`asclepius-rag eval --generate` with this version")
    from asclepius_rag.evaluation import QUESTION_SETS, load_questions
    from asclepius_rag.patient import PatientProfile

    questions = {q.id: q for q in load_questions(QUESTION_SETS[report.get("set", "dev")])}
    judge = FaithfulnessJudge(settings)
    out_rows = []
    for row in rows:
        q = questions[row["id"]]
        chunks = [chunks_by_id[i] for i in row["source_ids"] if i in chunks_by_id]
        profile = PatientProfile(days_since_surgery=q.days or 160).summary()  # as in eval
        v = judge.judge(q.question, row["answer"], chunks, profile)
        out_rows.append({"id": row["id"], "faithful": v.faithful,
                         "support_rate": v.support_rate, "claims": v.claims,
                         "latency_s": v.latency_s})
    rates = [r["support_rate"] for r in out_rows if r["support_rate"] is not None]
    report["judge"] = {
        "provider": judge.provider, "model": judge.model, "n": len(out_rows),
        "faithful": sum(r["faithful"] for r in out_rows) / len(out_rows),
        "claim_support": statistics.fmean(rates) if rates else None,
        "unsupported_claims": sum(c["verdict"] != "supported"
                                  for r in out_rows for c in r["claims"]),
        "rows": out_rows,
    }
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def agreement(report: dict[str, Any], labels_path: Path) -> dict[str, Any]:
    """Judge vs hand labels (answer-level faithful yes/no): accuracy and Cohen's kappa."""
    labels = yaml.safe_load(labels_path.read_text(encoding="utf-8"))
    name = labels.get("report")
    human = {k: bool(v["faithful"]) for k, v in labels["labels"].items()}
    judged = {r["id"]: r["faithful"] for r in report["judge"]["rows"]}
    ids = sorted(human.keys() & judged.keys())
    if not ids:
        raise ValueError("no overlap between labels and judged answers")
    tp = sum(human[i] and judged[i] for i in ids)
    tn = sum(not human[i] and not judged[i] for i in ids)
    fp = sum(not human[i] and judged[i] for i in ids)   # judge says faithful, human says not
    fn = sum(human[i] and not judged[i] for i in ids)
    n = len(ids)
    po = (tp + tn) / n
    p_yes = ((tp + fp) / n) * ((tp + fn) / n)
    p_no = ((tn + fn) / n) * ((tn + fp) / n)
    pe = p_yes + p_no
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return {"labels_for": name, "n": n, "accuracy": po, "kappa": kappa,
            "judge_lenient": fp, "judge_strict": fn,
            "disagreements": [i for i in ids if human[i] != judged[i]]}
