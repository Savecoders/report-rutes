"""Reproducible CLI for offline ingestion, matrix precomputation, and Chroma indexing."""

from __future__ import annotations

import argparse
import sys

from ruta_patrimonial.config import get_settings
from ruta_patrimonial.ingestion.chroma_builder import rebuild_chroma_collections
from ruta_patrimonial.ingestion.fichas_parser import (
    load_catalog_json,
    load_enriched_catalog,
    save_catalog_json,
)
from ruta_patrimonial.ingestion.graph_precompute import precompute_matrices
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build derived catalog, 48x48 pedestrian matrices, and ChromaDB collections."
    )
    parser.add_argument("--build-catalog", action="store_true", help="Parse and enrich 117 POIs.")
    parser.add_argument(
        "--build-matrices",
        action="store_true",
        help="Snap 48 in-BBox POIs and precompute standard + wheelchair 48x48 matrices.",
    )
    parser.add_argument(
        "--build-chroma",
        action="store_true",
        help=(
            "Index or resume 'normativa' and 'lugares' ChromaDB collections "
            "(skips existing IDs and retries on 429 RPM limits; requires GOOGLE_API_KEY)."
        ),
    )
    parser.add_argument(
        "--force-rebuild",
        action="store_true",
        help="With --build-chroma, delete and re-embed existing ChromaDB collections from scratch.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
        help="Embedding batch size for --build-chroma (default: 20, Free Tier friendly).",
    )
    args = parser.parse_args(argv)

    if not (args.build_catalog or args.build_matrices or args.build_chroma):
        parser.print_help()
        return 1

    settings = get_settings()
    catalog_path = settings.derived_dir / "catalog_enriched.json"
    matrices_path = settings.derived_dir / "matrices_48x48.npz"

    records = None
    if args.build_catalog or not catalog_path.exists():
        records = load_enriched_catalog(settings.fichas_path)
        save_catalog_json(records, catalog_path)
        in_bbox = sum(1 for r in records if r.in_graph_bbox)
        in_ch = sum(1 for r in records if r.in_historic_center)
        print(f"[catalog] Parsed {len(records)} POIs ({in_bbox} in BBox, {in_ch} in Historic Center) -> {catalog_path}")

    if args.build_matrices:
        if records is None:
            records = load_catalog_json(catalog_path)
        records, stats = precompute_matrices(settings.graph_path, records, matrices_path)
        save_catalog_json(records, catalog_path)
        unreachable = [r.id for r in records if r.in_graph_bbox and not r.wheelchair_reachable]
        print(
            f"[matrices] std=({stats['std_nodes']} nodes, {stats['std_edges']} edges) "
            f"wheel=({stats['wheel_nodes']} nodes, {stats['wheel_edges']} edges) "
            f"dropped(access_no={stats['dropped_access_no']}, steps={stats['dropped_steps']}, "
            f"la_ronda={stats['dropped_la_ronda']}) wheelchair_unreachable={unreachable}"
        )

    if args.build_chroma:
        if not settings.google_api_key:
            print("[error] GOOGLE_API_KEY is required for --build-chroma.", file=sys.stderr)
            return 2
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        if records is None:
            records = load_catalog_json(catalog_path)
        kb_chunks = chunk_knowledge_base(settings.kb_dir)
        embeddings = GoogleGenerativeAIEmbeddings(
            model=settings.gemini_embedding_model,
            google_api_key=settings.google_api_key,
        )
        counts = rebuild_chroma_collections(
            persist_dir=settings.resolved_chroma_dir,
            kb_chunks=kb_chunks,
            poi_records=records,
            embedding_function=embeddings,
            batch_size=args.batch_size,
            force_rebuild=args.force_rebuild,
            progress_fn=lambda msg: print(msg, flush=True),
        )
        print(f"[chroma] Collections ready using {settings.gemini_embedding_model}: {counts}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
