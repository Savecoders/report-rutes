"""LangChain 1.x orchestrator runtime (create_agent + InMemorySaver / optional SqliteSaver)."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncIterator
from typing import Any

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from ruta_patrimonial.agents.guardrails import check_prompt_injection
from ruta_patrimonial.agents.prompts import ORCHESTRATOR_SYSTEM_PROMPT
from ruta_patrimonial.agents.session_store import bind_thread_id
from ruta_patrimonial.agents.tools import ToolContext, build_agent_tools
from ruta_patrimonial.config import Settings

logger = logging.getLogger(__name__)

_TOOL_LABELS: dict[str, str] = {
    "consultar_normativa": "Consultando normativa de Ruta Patrimonial...",
    "buscar_lugares": "Buscando atractivos por afinidad semántica...",
    "planificar_itinerario": "Optimizando itinerario peatonal (OPTW)...",
    "identificar_placa": "Analizando fotografía con Gemini Visión...",
    "registrar_itinerario": "Validando datos y registrando reserva...",
}


def _maybe_enable_phoenix(settings: Settings) -> bool:
    """Optionally attach Arize Phoenix OpenInference tracing when ENABLE_PHOENIX=true."""
    if not settings.enable_phoenix:
        return False
    try:
        from openinference.instrumentation.langchain import LangChainInstrumentor
        from phoenix.otel import register

        tracer_provider = register(
            project_name="ruta-patrimonial-quito",
            endpoint=settings.phoenix_collector_endpoint,
        )
        LangChainInstrumentor().instrument(tracer_provider=tracer_provider)
        logger.info("Arize Phoenix tracing enabled (%s)", settings.phoenix_collector_endpoint)
        return True
    except Exception as exc:  # pragma: no cover - optional dependency
        logger.warning("Phoenix tracing skipped: %s", exc)
        return False


def _build_checkpointer(settings: Settings) -> tuple[Any, str, sqlite3.Connection | None]:
    if settings.checkpointer_backend == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver

            db_path = settings.resolved_sqlite_path
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path), check_same_thread=False)
            return SqliteSaver(conn), "sqlite", conn
        except ImportError:
            logger.warning(
                "langgraph-checkpoint-sqlite not installed; falling back to InMemorySaver."
            )
    return InMemorySaver(), "memory", None


class AgentRuntime:
    """Wraps the compiled LangChain 1.x agent with SSE streaming and graceful offline status."""

    def __init__(
        self,
        settings: Settings,
        tool_ctx: ToolContext,
        agent: Any | None = None,
        checkpointer_kind: str = "memory",
        sqlite_conn: sqlite3.Connection | None = None,
        phoenix_enabled: bool = False,
    ) -> None:
        self.settings = settings
        self.tool_ctx = tool_ctx
        self.tools = build_agent_tools(tool_ctx)
        self.agent = agent
        self.checkpointer_kind = checkpointer_kind
        self._sqlite_conn = sqlite_conn
        self.phoenix_enabled = phoenix_enabled

    @classmethod
    def from_settings(cls, settings: Settings, tool_ctx: ToolContext) -> AgentRuntime:
        phoenix_enabled = _maybe_enable_phoenix(settings)
        checkpointer, kind, conn = _build_checkpointer(settings)
        tools = build_agent_tools(tool_ctx)

        compiled_agent = None
        if settings.google_api_key:
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(
                model=settings.gemini_chat_model,
                temperature=settings.gemini_temperature,
                google_api_key=settings.google_api_key,
            )
            compiled_agent = create_agent(
                model=llm,
                tools=tools,
                system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
                checkpointer=checkpointer,
            )

        return cls(
            settings=settings,
            tool_ctx=tool_ctx,
            agent=compiled_agent,
            checkpointer_kind=kind,
            sqlite_conn=conn,
            phoenix_enabled=phoenix_enabled,
        )

    @property
    def llm_ready(self) -> bool:
        return self.agent is not None

    def close(self) -> None:
        if self._sqlite_conn is not None:
            self._sqlite_conn.close()
            self._sqlite_conn = None

    def serialize_session_state(self, thread_id: str) -> dict[str, Any]:
        st = self.tool_ctx.store.get(thread_id)
        return {
            "thread_id": thread_id,
            "wheelchair_mode": st.wheelchair_mode,
            "rain_mode": st.rain_mode,
            "itinerary": st.last_itinerary.model_dump(mode="json") if st.last_itinerary else None,
            "geojson": st.last_geojson,
            "comparison": [c.model_dump(mode="json") for c in st.comparison],
            "pending_disambiguation": st.pending_disambiguation,
            "reservations": st.reservations,
            "folium_url": (
                f"{self.tool_ctx.api_base_url}/sessions/{thread_id}/map/folium"
                if st.folium_html
                else None
            ),
        }

    async def stream_turn(
        self,
        thread_id: str,
        message: str,
        image_bytes: bytes | None = None,
        image_mime: str | None = None,
        wheelchair_mode: bool | None = None,
        rain_mode: bool | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Yield structured (event_name, payload) pairs for FastAPI SSE streaming."""
        state = self.tool_ctx.store.get(thread_id)
        if wheelchair_mode is not None:
            state.wheelchair_mode = wheelchair_mode
        if rain_mode is not None:
            state.rain_mode = rain_mode

        verdict = check_prompt_injection(message)
        if verdict.blocked:
            yield ("token", {"content": verdict.message or ""})
            yield ("state", self.serialize_session_state(thread_id))
            yield ("done", {"thread_id": thread_id, "guardrail": verdict.matched_rule})
            return

        image_id: str | None = None
        if image_bytes and image_mime:
            image_id = self.tool_ctx.store.put_image(thread_id, image_bytes, image_mime)

        if self.agent is None:
            yield (
                "error",
                {
                    "code": "missing_api_key",
                    "message": (
                        "Configura GOOGLE_API_KEY en el archivo .env para usar el chat "
                        "conversacional con Gemini. Mientras tanto puedes explorar los atractivos "
                        "y el comparador determinista de solvers."
                    ),
                },
            )
            yield ("done", {"thread_id": thread_id})
            return

        # Enrich user prompt cleanly with attached image_id and active accessibility/weather flags
        hints: list[str] = []
        if image_id:
            hints.append(
                f"[Imagen adjunta por el usuario: llama a identificar_placa(image_id='{image_id}')]"
            )
        if state.wheelchair_mode:
            hints.append("[Preferencia activa de interfaz: silla_de_ruedas=True]")
        if state.rain_mode:
            hints.append("[Preferencia activa de interfaz: lluvia=True]")
        user_content = f"{message.strip()}\n" + "\n".join(hints) if hints else message.strip()

        config = {"configurable": {"thread_id": thread_id}}
        input_payload = {"messages": [{"role": "user", "content": user_content}]}
        active_tools: set[str] = set()

        with bind_thread_id(thread_id):
            try:
                async for event in self.agent.astream(
                    input_payload,
                    config=config,
                    stream_mode="messages",
                ):
                    msg_chunk, metadata = event
                    msg_type = getattr(msg_chunk, "type", "")
                    node = (metadata or {}).get("langgraph_node", "")

                    # Detect tool invocations triggered by the model
                    tool_calls = getattr(msg_chunk, "tool_calls", None) or []
                    for tc in tool_calls:
                        t_name = tc.get("name")
                        if t_name and t_name not in active_tools:
                            active_tools.add(t_name)
                            yield (
                                "tool_start",
                                {
                                    "tool": t_name,
                                    "label": _TOOL_LABELS.get(t_name, f"Ejecutando {t_name}..."),
                                },
                            )

                    if msg_type == "tool":
                        t_name = getattr(msg_chunk, "name", None) or "tool"
                        active_tools.discard(t_name)
                        yield ("tool_end", {"tool": t_name, "ok": True})
                        continue

                    # Stream assistant tokens
                    if msg_type in {"AIMessageChunk", "ai"} and node in {"model", "agent", ""}:
                        content = getattr(msg_chunk, "content", "")
                        if isinstance(content, str) and content:
                            yield ("token", {"content": content})
                        elif isinstance(content, list):
                            for part in content:
                                if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                                    yield ("token", {"content": part["text"]})

                yield ("state", self.serialize_session_state(thread_id))
                yield ("done", {"thread_id": thread_id})
            except Exception as exc:
                logger.exception("Error streaming turn for thread %s", thread_id)
                yield ("error", {"code": "agent_error", "message": str(exc)})
                yield ("done", {"thread_id": thread_id})
