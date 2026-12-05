"""Command-line entry point: `asclepius-rag <command>`."""

from __future__ import annotations

import argparse
import logging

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
    # Step 3: ask, eval   ·   Step 4: serve

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING if args.quiet else logging.INFO,
                        format="%(levelname)-7s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args.func(args)


if __name__ == "__main__":
    main()
