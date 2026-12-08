"""REST and SSE endpoints for Ruta Patrimonial Quito."""

from __future__ import annotations

import io
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from ruta_patrimonial.agents.orchestrator import AgentRuntime
from ruta_patrimonial.agents.retrieval import normalize_text
from ruta_patrimonial.agents.tools import read_reservations_file
from ruta_patrimonial.api.schemas import (
    ChatStreamJsonRequest,
    HealthResponse,
    PoiListResponse,
    ReservationListResponse,
    RouteCompareRequest,
    RouteCompareResponse,
    validate_thread_id,
)
from ruta_patrimonial.domain.models import PoiRecord
from ruta_patrimonial.maps.folium_builder import build_folium_html
from ruta_patrimonial.maps.geojson_builder import build_itinerary_geojson
from ruta_patrimonial.routing.planner import PlanRequest

ALLOWED_IMAGE_MIMES: frozenset[str] = frozenset({"image/png", "image/jpeg", "image/webp"})
ALLOWED_IMAGE_FORMATS: frozenset[str] = frozenset({"PNG", "JPEG", "WEBP"})
MAX_MESSAGE_LENGTH: int = 4000


def _verify_image_bytes(data: bytes) -> None:
    """Validate actual image file signature/structure using Pillow."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=400,
                    detail="Contenido de imagen inválido. Solo se aceptan PNG, JPEG o WebP reales.",
                )
            img.verify()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="El archivo adjunto no es una imagen PNG, JPEG o WebP válida.",
        ) from exc

router = APIRouter(prefix="/api", tags=["ruta-patrimonial"])


def _get_runtime(request: Request) -> AgentRuntime:
    runtime: AgentRuntime | None = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(status_code=503, detail="Servicio aún inicializando.")
    return runtime


def _parse_optional_bool(raw: Any) -> bool | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in {"true", "1", "yes", "si", "on"}:
        return True
    if s in {"false", "0", "no", "off"}:
        return False
    return None


def _sse_frame(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    rt = _get_runtime(request)
    catalog = rt.tool_ctx.graph_service.catalog
    return HealthResponse(
        status="ok",
        catalog_total=len(catalog),
        catalog_in_bbox=sum(1 for p in catalog if p.in_graph_bbox),
        catalog_historic_center=sum(1 for p in catalog if p.in_historic_center),
        graph_loaded=rt.tool_ctx.graph_service.g_std is not None,
        graph_stats=rt.tool_ctx.graph_service.graph_stats,
        chroma_ready=(
            rt.tool_ctx.retriever.normativa_store is not None
            and rt.tool_ctx.retriever.lugares_store is not None
        ),
        llm_ready=rt.llm_ready,
        chat_model=rt.settings.gemini_chat_model,
        embedding_model=rt.settings.gemini_embedding_model,
        checkpointer_backend=rt.checkpointer_kind,
        phoenix_enabled=rt.phoenix_enabled,
    )


@router.get("/pois", response_model=PoiListResponse)
async def list_pois(
    request: Request,
    in_bbox: bool | None = Query(default=None),
    historic_center: bool | None = Query(default=None),
    parish: str | None = Query(default=None),
    poi_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    include_duplicates: bool = Query(default=False),
) -> PoiListResponse:
    rt = _get_runtime(request)
    items = rt.tool_ctx.graph_service.catalog

    if not include_duplicates:
        items = [p for p in items if p.duplicate_of is None]
    if in_bbox is not None:
        items = [p for p in items if p.in_graph_bbox is in_bbox]
    if historic_center is not None:
        items = [p for p in items if p.in_historic_center is historic_center]
    if parish:
        pn = normalize_text(parish)
        items = [p for p in items if pn in normalize_text(p.parish)]
    if poi_type:
        pt = poi_type.strip().lower()
        items = [p for p in items if p.poi_type.lower() == pt]
    if q:
        qn = normalize_text(q)
        items = [
            p
            for p in items
            if qn in normalize_text(p.name)
            or qn in normalize_text(p.description)
            or any(qn in normalize_text(a) for a in p.aliases)
        ]

    return PoiListResponse(total=len(items), items=items)


@router.get("/pois/{poi_id}", response_model=PoiRecord)
async def get_poi(request: Request, poi_id: str) -> PoiRecord:
    rt = _get_runtime(request)
    poi = rt.tool_ctx.graph_service.get_poi(poi_id.strip().upper())
    if poi is None:
        raise HTTPException(status_code=404, detail=f"Atractivo '{poi_id}' no encontrado.")
    return poi


@router.post("/chat/stream")
async def chat_stream(request: Request) -> StreamingResponse:
    rt = _get_runtime(request)
    content_type = (request.headers.get("content-type") or "").lower()

    image_bytes: bytes | None = None
    image_mime: str | None = None
    wheelchair: bool | None = None
    rain: bool | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        thread_id = validate_thread_id(str(form.get("thread_id") or "default"))
        message = str(form.get("message") or "").strip()
        if len(message) > MAX_MESSAGE_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"El mensaje supera el límite máximo de {MAX_MESSAGE_LENGTH} caracteres.",
            )
        wheelchair = _parse_optional_bool(form.get("wheelchair"))
        rain = _parse_optional_bool(form.get("rain"))

        upload = form.get("image")
        if isinstance(upload, UploadFile) and upload.filename:
            mime = (upload.content_type or "").lower()
            if mime not in ALLOWED_IMAGE_MIMES:
                raise HTTPException(
                    status_code=400,
                    detail="Formato de imagen no soportado. Usa PNG, JPEG o WebP.",
                )
            data = await upload.read(rt.settings.max_upload_bytes + 1)
            if len(data) > rt.settings.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="La imagen supera el límite máximo de 5 MB.",
                )
            _verify_image_bytes(data)
            image_bytes = data
            image_mime = mime

        if not message:
            if image_bytes:
                message = "¿Qué lugar aparece en esta imagen? ¿Lo puedo agregar a mi itinerario?"
            else:
                raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")
    else:
        try:
            raw_body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Cuerpo JSON inválido.") from exc
        try:
            parsed = ChatStreamJsonRequest.model_validate(raw_body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        thread_id = validate_thread_id(parsed.thread_id)
        message = parsed.message.strip()
        if not message:
            raise HTTPException(status_code=422, detail="El mensaje no puede estar vacío.")
        wheelchair = parsed.wheelchair
        rain = parsed.rain

    async def event_generator():
        async for ev_name, payload in rt.stream_turn(
            thread_id=thread_id,
            message=message,
            image_bytes=image_bytes,
            image_mime=image_mime,
            wheelchair_mode=wheelchair,
            rain_mode=rain,
        ):
            yield _sse_frame(ev_name, payload)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions/{thread_id}/state")
async def get_session_state(request: Request, thread_id: str) -> dict[str, Any]:
    rt = _get_runtime(request)
    tid = validate_thread_id(thread_id)
    return rt.serialize_session_state(tid)


@router.delete("/sessions/{thread_id}")
async def reset_session(request: Request, thread_id: str) -> dict[str, str]:
    rt = _get_runtime(request)
    tid = validate_thread_id(thread_id)
    rt.tool_ctx.store.reset_thread(tid)
    disk_file = rt.tool_ctx.exports_dir / f"{tid}_latest.html"
    disk_file.unlink(missing_ok=True)
    return {"status": "reset", "thread_id": tid}


@router.get("/sessions/{thread_id}/map/folium")
async def get_session_folium_map(
    request: Request,
    thread_id: str,
    download: bool = Query(default=False),
) -> HTMLResponse:
    rt = _get_runtime(request)
    tid = validate_thread_id(thread_id)
    state = rt.tool_ctx.store.get(tid)
    html_content = state.folium_html

    if html_content is None:
        disk_file = rt.tool_ctx.exports_dir / f"{tid}_latest.html"
        if disk_file.exists():
            html_content = disk_file.read_text(encoding="utf-8")

    if html_content is None:
        raise HTTPException(
            status_code=404,
            detail="Aún no existe un mapa generado para esta sesión.",
        )

    headers: dict[str, str] = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="ruta_patrimonial_{tid}.html"'
    return HTMLResponse(content=html_content, headers=headers)


@router.post("/routes/compare", response_model=RouteCompareResponse)
async def compare_routes(
    request: Request,
    body: RouteCompareRequest,
) -> RouteCompareResponse:
    """Deterministic OPTW calculation & 3-solver comparison without consuming LLM tokens."""
    rt = _get_runtime(request)
    plan_req = PlanRequest(
        start_poi_id=body.start_poi_id,
        start_name=body.start_name,
        start_lat=body.start_lat,
        start_lon=body.start_lon,
        candidates=body.candidates,
        start_time=body.start_time,
        budget_min=body.budget_min,
        date_iso=body.date_iso,
        excluded_types=body.excluded_types,
        must_include_ids=body.must_include_ids,
        wheelchair_mode=body.wheelchair_mode,
        rain_mode=body.rain_mode,
        include_lunch=body.include_lunch,
        solver=body.solver,
    )
    itinerary = rt.tool_ctx.planner.plan(plan_req)
    comparison = rt.tool_ctx.planner.compare_solvers(plan_req)
    excluded_lookup = {p.id: p for p in rt.tool_ctx.graph_service.catalog}
    geojson = build_itinerary_geojson(itinerary, excluded_lookup=excluded_lookup)

    folium_url: str | None = None
    if body.thread_id:
        tid = validate_thread_id(body.thread_id)
        export_file = rt.tool_ctx.exports_dir / f"{tid}_latest.html"
        folium_html = build_folium_html(
            itinerary, output_path=export_file, api_base_url=rt.tool_ctx.api_base_url
        )
        st = rt.tool_ctx.store.get(tid)
        st.last_itinerary = itinerary
        st.last_geojson = geojson
        st.folium_html = folium_html
        st.comparison = comparison
        st.wheelchair_mode = body.wheelchair_mode
        st.rain_mode = body.rain_mode
        folium_url = f"/api/sessions/{tid}/map/folium"

    return RouteCompareResponse(
        itinerary=itinerary,
        geojson=geojson,
        comparison=comparison,
        folium_url=folium_url,
    )


@router.get("/reservations", response_model=ReservationListResponse)
async def list_reservations(request: Request) -> ReservationListResponse:
    rt = _get_runtime(request)
    items = read_reservations_file(rt.tool_ctx.reservations_path)
    return ReservationListResponse(total=len(items), items=items)
