"""Command-line entry point: `asclepius-rag <command>`."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from asclepius_rag import __version__
from asclepius_rag.config import get_settings


def _cmd_config(_: argparse.Namespace) -> None:
    settings = get_settings()
    for key, value in vars(settings).items():
        if "key" in key and value:
            value = "***"
        print(f"{key:28} {value}")


def _cmd_parse(args: argparse.Namespace) -> None:
    from asclepius_rag.ingest.pipeline import CHUNKS_PATH, parse_all, summarize

    chunks = parse_all(args.only, args.max_chars, args.overlap)
    print(summarize(chunks))
    print(f"\nwrote {CHUNKS_PATH}")


def _cmd_index(args: argparse.Namespace) -> None:
    from asclepius_rag.ingest.pipeline import index_chunks, read_chunks

    counts = index_chunks(read_chunks(), get_settings(), reset=args.reset)
    print("indexed:", counts)


def _cmd_ingest(args: argparse.Namespace) -> None:
    from asclepius_rag.ingest.pipeline import index_chunks, parse_all, summarize

    chunks = parse_all(args.only, args.max_chars, args.overlap)
    print(summarize(chunks))
    counts = index_chunks(chunks, get_settings(), reset=args.reset)
    print("indexed:", counts)


def _cmd_search(args: argparse.Namespace) -> None:
    """Raw vector search, to sanity-check the index (not the full RAG retrieval)."""
    from asclepius_rag.embeddings import OllamaEmbedder
    from asclepius_rag.vectorstore import FOODS, GUIDELINES, VectorStore

    settings = get_settings()
    embedder = OllamaEmbedder(settings.ollama_embed_model, settings.ollama_host)
    store = VectorStore(settings.chroma_dir, settings.collection_prefix)
    query_vec = embedder.embed_query(args.query)
    kinds = [GUIDELINES, FOODS] if args.collection == "all" else [args.collection]
    for kind in kinds:
        print(f"\n── {kind} ──")
        for hit in store.query(kind, query_vec, args.k):
            m = hit.metadata
            pages = f" p.{m['page_start']}" if "page_start" in m else ""
            print(f"[{hit.similarity:.3f}] {m['organization']}{pages} · {m.get('heading', '')[:80]}")
            print(f"         {hit.text[:args.width].replace(chr(10), ' ')}")


def _cmd_ask(args: argparse.Namespace) -> None:
    from asclepius_rag.patient import PatientProfile
    from asclepius_rag.rag import AsclepiusRAG

    settings = get_settings()
    patient = PatientProfile(
        days_since_surgery=args.days, technique=args.technique,
        daily_protein_g=settings.default_daily_protein_g,
        daily_water_ml=settings.default_daily_water_ml,
        max_meal_volume_ml=args.max_volume or settings.default_max_meal_volume_ml,
    )
    res = AsclepiusRAG(settings, retrieval_mode=args.mode).ask(args.question, patient)
    print(f"\n{res.answer}\n")
    print(f"── {res.badge} · {res.llm_mode}"
          + (f" · guardrail={res.guardrail}" if res.guardrail else "")
          + f" · {res.timings.get('total_s', 0):.1f}s")
    if res.notice:
        print(f"   notice: {res.notice}")
    for s in res.sources:
        mark = "*" if s.n in res.cited else " "
        page = f" p.{s.page}" if s.page else ""
        print(f" {mark}[{s.n}] {s.organization}{page} · {s.heading[:90]}")


def _cmd_eval(args: argparse.Namespace) -> None:
    from asclepius_rag.evaluation import run

    _, md_path = run(get_settings(), tuple(args.modes), args.generate, args.k, args.k_foods,
                     args.name, args.set, args.safety)
    print(md_path.read_text(encoding="utf-8"))
    print(f"saved {md_path} (+ .json)")


def _cmd_rescore(args: argparse.Namespace) -> None:
    from asclepius_rag.evaluation import rescore

    for path in args.reports:
        print(f"rescored {rescore(Path(path))}")


def _cmd_judge(args: argparse.Namespace) -> None:
    import json

    from asclepius_rag.evaluation import render_markdown
    from asclepius_rag.ingest.pipeline import read_chunks
    from asclepius_rag.judge import agreement, judge_report

    path = Path(args.report)
    if args.labels_only:
        report = json.loads(path.read_text(encoding="utf-8"))
    else:
        report = judge_report(path, get_settings(), {c.id: c for c in read_chunks()})
    if args.labels:
        report["judge"]["agreement"] = agreement(report, Path(args.labels))
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = path.with_suffix(".md")
    md.write_text(render_markdown(report), encoding="utf-8")
    text = md.read_text(encoding="utf-8")
    print(text[text.index("## Faithfulness judge"):])


def _cmd_stats(_: argparse.Namespace) -> None:
    from asclepius_rag.vectorstore import VectorStore

    settings = get_settings()
    for name, n in VectorStore(settings.chroma_dir, settings.collection_prefix).counts().items():
        print(f"{name:30} {n:6d}")


def _add_parse_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--only", nargs="+", metavar="SOURCE_ID", help="parse only these sources")
    p.add_argument("--max-chars", type=int, default=1200, help="max chunk size (chars)")
    p.add_argument("--overlap", type=int, default=200, help="overlap between chunks (chars)")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="asclepius-rag", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-q", "--quiet", action="store_true", help="only show warnings")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("config", help="show the active configuration").set_defaults(func=_cmd_config)

    p = sub.add_parser("parse", help="parse sources into data/processed/chunks.jsonl")
    _add_parse_args(p)
    p.set_defaults(func=_cmd_parse)

    p = sub.add_parser("index", help="embed chunks.jsonl and store them in ChromaDB")
    p.add_argument("--reset", action="store_true", help="drop existing collections first")
    p.set_defaults(func=_cmd_index)

    p = sub.add_parser("ingest", help="parse + index")
    _add_parse_args(p)
    p.add_argument("--reset", action="store_true", help="drop existing collections first")
    p.set_defaults(func=_cmd_ingest)

    p = sub.add_parser("search", help="raw vector search over the index")
    p.add_argument("query")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--collection", choices=["all", "guidelines", "foods"], default="all")
    p.add_argument("--width", type=int, default=220, help="preview characters per hit")
    p.set_defaults(func=_cmd_search)

    sub.add_parser("stats", help="count indexed chunks").set_defaults(func=_cmd_stats)

    p = sub.add_parser("ask", help="answer a question with the full RAG pipeline")
    p.add_argument("question")
    p.add_argument("--mode", choices=["mvp", "bm25", "vector", "hybrid", "rerank"],
                   help="retrieval mode (default: RETRIEVAL_MODE, hybrid)")
    p.add_argument("--days", type=int, help="days since surgery (sets the recovery phase)")
    p.add_argument("--technique", help='e.g. "manga gástrica"')
    p.add_argument("--max-volume", type=int, help="prescribed max ml per intake")
    p.set_defaults(func=_cmd_ask)

    p = sub.add_parser("eval", help="evaluate retrieval, guardrails and (optionally) answers")
    p.add_argument("--modes", nargs="+", default=["mvp", "bm25", "vector", "hybrid"],
                   choices=["mvp", "bm25", "vector", "hybrid", "rerank"])
    p.add_argument("--generate", action="store_true", help="also generate answers (slow)")
    p.add_argument("-k", type=int, default=5, help="guideline chunks retrieved")
    p.add_argument("--k-foods", type=int, default=3, help="food records retrieved")
    p.add_argument("--set", choices=["dev", "test"], default="dev",
                   help="dev = questions.yaml (tuned on), test = held-out test_questions.yaml")
    p.add_argument("--safety", action="store_true",
                   help="also score the LLM safety classifier (one LLM call per question)")
    p.add_argument("--name", help="results file name (default: <set>-<timestamp>)")
    p.set_defaults(func=_cmd_eval)

    p = sub.add_parser("judge", help="LLM-as-judge faithfulness check of saved answers")
    p.add_argument("report", metavar="JSON", help="eval/results/<name>.json with answers")
    p.add_argument("--labels", help="hand labels (eval/judge_labels.yaml) to measure agreement")
    p.add_argument("--labels-only", action="store_true",
                   help="only recompute agreement with --labels, don't re-run the judge")
    p.set_defaults(func=_cmd_judge)

    p = sub.add_parser("rescore", help="re-score saved answers after fixing labels or scorers")
    p.add_argument("reports", nargs="+", metavar="JSON", help="eval/results/<name>.json")
    p.set_defaults(func=_cmd_rescore)
    # Step 4: serve

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING if args.quiet else logging.INFO,
                        format="%(levelname)-7s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args.func(args)


if __name__ == "__main__":
    main()
