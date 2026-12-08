"""FastAPI application factory with singleton lifespan initialization."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ruta_patrimonial import __version__
from ruta_patrimonial.agents.orchestrator import AgentRuntime
from ruta_patrimonial.agents.retrieval import HybridRetriever
from ruta_patrimonial.agents.session_store import SessionCatalogStore
from ruta_patrimonial.agents.tools import ToolContext, make_gemini_vision_fn
from ruta_patrimonial.api.routes import router
from ruta_patrimonial.config import Settings, get_settings
from ruta_patrimonial.ingestion.chroma_builder import (
    COSINE_METADATA,
    LUGARES_COLLECTION,
    NORMATIVA_COLLECTION,
)
from ruta_patrimonial.ingestion.fichas_parser import load_enriched_catalog, save_catalog_json
from ruta_patrimonial.ingestion.graph_precompute import precompute_matrices
from ruta_patrimonial.ingestion.kb_chunker import chunk_knowledge_base
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.planner import ItineraryPlanner

logger = logging.getLogger(__name__)


def _try_load_chroma(settings: Settings) -> tuple[Any | None, Any | None]:
    """Attach persisted ChromaDB cosine collections when built and GOOGLE_API_KEY is set."""
    chroma_dir = settings.resolved_chroma_dir
    if not settings.google_api_key or not chroma_dir.exists():
        return None, None
    try:
        import chromadb
        from langchain_chroma import Chroma
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        client = chromadb.PersistentClient(path=str(chroma_dir))
        names = {c.name for c in client.list_collections()}
        if not {NORMATIVA_COLLECTION, LUGARES_COLLECTION} <= names:
            logger.info("Chroma collections not built yet; using offline hybrid BM25 fallback.")
            return None, None

        embeddings = GoogleGenerativeAIEmbeddings(
            model=settings.gemini_embedding_model,
            google_api_key=settings.google_api_key,
        )
        norm_store = Chroma(
            client=client,
            collection_name=NORMATIVA_COLLECTION,
            embedding_function=embeddings,
            collection_metadata=COSINE_METADATA,
        )
        poi_store = Chroma(
            client=client,
            collection_name=LUGARES_COLLECTION,
            embedding_function=embeddings,
            collection_metadata=COSINE_METADATA,
        )
        return norm_store, poi_store
    except Exception as exc:  # pragma: no cover - defensive runtime check
        logger.warning("Could not load ChromaDB collections (%s); using BM25 fallback.", exc)
        return None, None


def create_app(
    settings: Settings | None = None,
    *,
    load_full_graph: bool = True,
    exports_dir: Path | None = None,
    reservations_path: Path | None = None,
) -> FastAPI:
    """Create configured FastAPI app with one-time lifespan loading of graph and agents."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        catalog_path = cfg.derived_dir / "catalog_enriched.json"
        matrices_path = cfg.derived_dir / "matrices_48x48.npz"

        if not catalog_path.exists() or not matrices_path.exists():
            logger.info("Derived catalog/matrices missing; generating offline artifacts...")
            records = load_enriched_catalog(cfg.fichas_path)
            records, _ = precompute_matrices(cfg.graph_path, records, matrices_path)
            save_catalog_json(records, catalog_path)

        gs = GraphService.from_derived(
            catalog_path=catalog_path,
            matrices_path=matrices_path,
            graph_path=cfg.graph_path if load_full_graph else None,
        )
        kb_chunks = chunk_knowledge_base(cfg.kb_dir)
        norm_store, poi_store = _try_load_chroma(cfg)
        retriever = HybridRetriever(
            catalog=gs.catalog,
            kb_chunks=kb_chunks,
            normativa_store=norm_store,
            lugares_store=poi_store,
        )
        vision_fn = (
            make_gemini_vision_fn(cfg.gemini_vision_model, cfg.google_api_key)
            if cfg.google_api_key
            else None
        )
        tool_ctx = ToolContext(
            graph_service=gs,
            planner=ItineraryPlanner(gs),
            retriever=retriever,
            store=SessionCatalogStore(),
            exports_dir=exports_dir or cfg.exports_dir,
            reservations_path=reservations_path or cfg.reservations_path,
            vision_fn=vision_fn,
            api_base_url="/api",
        )
        runtime = AgentRuntime.from_settings(cfg, tool_ctx)
        app.state.runtime = runtime
        try:
            yield
        finally:
            runtime.close()

    app = FastAPI(
        title="Ruta Patrimonial Quito API",
        description=(
            "Asistente conversacional híbrido (LLM + OPTW determinista sobre grafo peatonal) "
            "para itinerarios turísticos en el Centro Histórico de Quito."
        ),
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
