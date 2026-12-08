"""The 5 specialized LangChain @tool agents bound to deterministic backend services."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from filelock import FileLock
from langchain_core.tools import BaseTool, tool

from ruta_patrimonial.agents.prompts import VISION_PLAQUE_PROMPT
from ruta_patrimonial.agents.retrieval import HybridRetriever, normalize_excluded_types
from ruta_patrimonial.agents.session_store import SessionCatalogStore, get_active_thread_id
from ruta_patrimonial.domain.constants import DEFAULT_LUGARES_TOP_K, DEFAULT_NORMATIVA_TOP_K
from ruta_patrimonial.domain.models import ReservationRequest, SolverName
from ruta_patrimonial.domain.validation import validate_reservation
from ruta_patrimonial.maps.folium_builder import build_folium_html
from ruta_patrimonial.maps.geojson_builder import build_itinerary_geojson
from ruta_patrimonial.routing.graph_service import GraphService
from ruta_patrimonial.routing.planner import CandidateInput, ItineraryPlanner, PlanRequest

VisionCallable = Callable[[bytes, str], dict[str, Any]]


@dataclass(slots=True)
class ToolContext:
    graph_service: GraphService
    planner: ItineraryPlanner
    retriever: HybridRetriever
    store: SessionCatalogStore
    exports_dir: Path
    reservations_path: Path
    vision_fn: VisionCallable | None = None
    api_base_url: str = "/api"
    normativa_top_k: int = DEFAULT_NORMATIVA_TOP_K
    lugares_top_k: int = DEFAULT_LUGARES_TOP_K


def make_gemini_vision_fn(model_name: str, api_key: str) -> VisionCallable:
    """Build a Gemini Vision extractor callable for patrimonial plaques."""
    from langchain_core.messages import HumanMessage
    from langchain_google_genai import ChatGoogleGenerativeAI

    vision_llm = ChatGoogleGenerativeAI(
        model=model_name,
        temperature=0.0,
        google_api_key=api_key,
    )

    def _extract(image_bytes: bytes, mime_type: str) -> dict[str, Any]:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        msg = HumanMessage(
            content=[
                {"type": "text", "text": VISION_PLAQUE_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
            ]
        )
        reply = vision_llm.invoke([msg])
        raw = reply.content if isinstance(reply.content, str) else json.dumps(reply.content)
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
        return json.loads(cleaned)

    return _extract


def read_reservations_file(path: Path) -> list[dict[str, str]]:
    """Parse saved reservation blocks from registro_itinerarios.txt."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    blocks = [b.strip() for b in text.split("=" * 60) if b.strip()]
    out: list[dict[str, str]] = []
    for block in blocks:
        entry: dict[str, str] = {"raw": block}
        for line in block.splitlines():
            if ": " in line:
                k, v = line.split(": ", 1)
                entry[k.strip().lower()] = v.strip()
        out.append(entry)
    return out


def build_agent_tools(ctx: ToolContext) -> list[BaseTool]:
    """Instantiate the 5 specialized @tool functions closing over ToolContext."""

    @tool
    def consultar_normativa(pregunta: str) -> str:
        """Consulta las reglas internas de Ruta Patrimonial Quito (Guía Operativa y Recomendaciones).
        Devuelve fragmentos anclados con cita de sección exacta, o 'No tengo esa información'."""
        hits, backend = ctx.retriever.search_normativa(pregunta, top_k=ctx.normativa_top_k)
        if not hits:
            return json.dumps(
                {
                    "found": False,
                    "backend": backend,
                    "message": "No tengo esa información",
                    "matches": [],
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "found": True,
                "backend": backend,
                "matches": [
                    {
                        "citation": h.chunk.citation,
                        "source_file": h.chunk.source_file,
                        "section_number": h.chunk.section_number,
                        "score": h.score,
                        "content": h.chunk.content,
                    }
                    for h in hits
                ],
            },
            ensure_ascii=False,
        )

    @tool
    def buscar_lugares(
        consulta: str,
        gustos_positivos: list[str] | None = None,
        excluir_categorias: list[str] | None = None,
        solo_centro_historico: bool = True,
        admiten_mascotas: bool | None = None,
        modo_puntual: bool = False,
    ) -> str:
        """Busca atractivos turísticos reales en Quito por similitud semántica + alias.
        Usa modo_puntual=True al buscar un sitio específico (activa desambiguación de homónimos).
        Pasa excluir_categorias (ej. ['teatro']) cuando el turista rechaza un tipo de lugar."""
        thread_id = get_active_thread_id()
        combined_query = " ".join([consulta, *(gustos_positivos or [])]).strip()
        resp = ctx.retriever.search_lugares(
            query=combined_query,
            top_k=ctx.lugares_top_k,
            excluded_categories=excluir_categorias,
            only_historic_center=solo_centro_historico,
            pets_allowed=admiten_mascotas,
            pointed_lookup=modo_puntual,
        )

        # Persist exact similarity scores & negative filters in SessionCatalogStore
        ctx.store.put_scores(thread_id, {h.poi.id: h.similarity for h in resp.results})
        state = ctx.store.get(thread_id)
        if excluir_categorias:
            state.excluded_categories = sorted(
                set(state.excluded_categories) | normalize_excluded_types(excluir_categorias)
            )
        if resp.needs_disambiguation:
            state.pending_disambiguation = [
                {
                    "id": o.poi.id,
                    "nombre": o.poi.name,
                    "poi_type": o.poi.poi_type,
                    "direccion": o.poi.address,
                    "horario": o.poi.schedule.raw_text,
                    "similitud": o.similarity,
                }
                for o in resp.disambiguation_options
            ]

        return json.dumps(
            {
                "backend": resp.backend,
                "needs_disambiguation": resp.needs_disambiguation,
                "disambiguation_reason": resp.disambiguation_reason,
                "disambiguation_options": [
                    {
                        "id": o.poi.id,
                        "nombre": o.poi.name,
                        "poi_type": o.poi.poi_type,
                        "direccion": o.poi.address,
                        "horario": o.poi.schedule.raw_text,
                        "similitud": o.similarity,
                    }
                    for o in resp.disambiguation_options
                ],
                "unlisted_notes": resp.unlisted_notes,
                "outside_graph_bbox": [
                    {"id": h.poi.id, "nombre": h.poi.name, "parroquia": h.poi.parish, "similitud": h.similarity}
                    for h in resp.outside_bbox_hits
                ],
                "results": [
                    {
                        "id": h.poi.id,
                        "nombre": h.poi.name,
                        "poi_type": h.poi.poi_type,
                        "parroquia": h.poi.parish,
                        "lat": h.poi.lat,
                        "lon": h.poi.lon,
                        "interes": h.similarity,
                        "duracion_min": h.poi.duration_min,
                        "duracion_fuente": h.poi.duration_source,
                        "precio_usd": h.poi.price_usd,
                        "precio_nota": h.poi.price_note,
                        "horario": h.poi.schedule.raw_text,
                        "admiten_mascotas": h.poi.pets_allowed,
                        "interior": h.poi.indoor,
                        "es_almuerzo": h.poi.is_lunch_spot,
                        "match_source": h.match_source,
                    }
                    for h in resp.results
                ],
            },
            ensure_ascii=False,
        )

    @tool
    def planificar_itinerario(
        inicio: dict[str, Any],
        candidatos: list[dict[str, Any]],
        hora_inicio: str,
        minutos_disponibles: int,
        fecha: str,
        silla_de_ruedas: bool = False,
        lluvia: bool = False,
        obligatorios: list[str] | None = None,
        excluir_categorias: list[str] | None = None,
        solver: str = "branch_and_bound",
        incluir_almuerzo: bool | None = None,
    ) -> str:
        """Calcula el itinerario peatonal óptimo (Orienteering Problem con ventanas horarias).
        inicio: {'nombre': ..., 'lat': ..., 'lon': ...} (o {'id': 'ATR-148'}).
        candidatos: [{'id': 'ATR-085', 'nombre': ..., 'lat': ..., 'lon': ..., 'interes': 0.71,
                      'duracion_min': 30, 'horario': '...'}, ...]"""
        thread_id = get_active_thread_id()
        state = ctx.store.get(thread_id)

        # Resolve start POI deterministically from catalog
        start_id: str | None = None
        raw_start_id = str(inicio.get("id", "")).strip()
        raw_start_name = str(inicio.get("nombre", inicio.get("name", ""))).strip()
        resolved_start = ctx.retriever.resolve_single_poi(raw_start_id or raw_start_name)
        if resolved_start is not None:
            start_id = resolved_start.id

        # Resolve candidates deterministically (never trusting rounded LLM coordinates/schedules)
        cand_inputs: list[CandidateInput] = []
        unknown_notes: list[str] = []
        for item in candidatos:
            key = str(item.get("id") or item.get("poi_id") or item.get("nombre") or item.get("name") or "").strip()
            poi = ctx.retriever.resolve_single_poi(key)
            if poi is None:
                unknown_notes.append(f"'{key}' no figura en el catálogo oficial de atractivos.")
                continue
            llm_score = item.get("interes", item.get("interest"))
            stored_score = state.scores_by_poi.get(poi.id)
            score = float(stored_score) if stored_score is not None else float(llm_score if llm_score is not None else 0.65)
            score = max(0.0, min(1.0, score))
            cand_inputs.append(
                CandidateInput(
                    poi_id=poi.id,
                    interest=score,
                    mandatory=bool(item.get("obligatorio", item.get("mandatory", False))),
                )
            )

        # Resolve mandatory stop names/IDs (e.g. newly scanned plaque)
        must_ids: list[str] = []
        for m in obligatorios or []:
            mp = ctx.retriever.resolve_single_poi(str(m))
            if mp is not None:
                must_ids.append(mp.id)

        prev_stop_ids = (
            [s.poi_id for s in state.last_itinerary.stops if s.poi_id.startswith("ATR-")]
            if state.last_itinerary is not None
            else []
        )

        # Merge explicit session exclusions and mode flags
        all_excluded = sorted(
            set(state.excluded_categories) | normalize_excluded_types(excluir_categorias)
        )
        use_wheelchair = bool(silla_de_ruedas or state.wheelchair_mode)
        use_rain = bool(lluvia or state.rain_mode)
        solver_name: SolverName = (
            solver if solver in ("greedy", "branch_and_bound", "ortools") else "branch_and_bound"
        )

        req = PlanRequest(
            start_poi_id=start_id,
            start_name=raw_start_name or None,
            start_lat=float(inicio["lat"]) if "lat" in inicio and inicio["lat"] is not None else None,
            start_lon=float(inicio["lon"]) if "lon" in inicio and inicio["lon"] is not None else None,
            candidates=cand_inputs,
            start_time=hora_inicio,
            budget_min=int(minutos_disponibles),
            date_iso=fecha,
            excluded_types=all_excluded,
            must_include_ids=must_ids,
            previous_stop_ids=prev_stop_ids,
            wheelchair_mode=use_wheelchair,
            rain_mode=use_rain,
            include_lunch=incluir_almuerzo,
            solver=solver_name,
        )

        itinerary = ctx.planner.plan(req)
        comparison = ctx.planner.compare_solvers(req)
        excluded_lookup = {p.id: p for p in ctx.graph_service.catalog}
        geojson = build_itinerary_geojson(itinerary, excluded_lookup=excluded_lookup)
        export_file = ctx.exports_dir / f"{thread_id}_latest.html"
        folium_html = build_folium_html(
            itinerary, output_path=export_file, api_base_url=ctx.api_base_url
        )

        # Save verified structured output to SessionCatalogStore for UI & Folium endpoint
        state.last_itinerary = itinerary
        state.last_geojson = geojson
        state.folium_html = folium_html
        state.comparison = comparison
        state.pending_disambiguation = []

        return json.dumps(
            {
                "solver": itinerary.solver,
                "fecha": itinerary.date_iso,
                "dia": itinerary.weekday_name,
                "inicio": itinerary.start_name,
                "hora_inicio": itinerary.start_time,
                "hora_fin": itinerary.end_time,
                "minutos_disponibles": itinerary.budget_min,
                "minutos_usados": itinerary.used_min,
                "distancia_caminata_m": itinerary.total_walk_distance_m,
                "interes_total": itinerary.total_interest,
                "costo_entradas_usd_por_persona": itinerary.entry_cost_usd_per_person,
                "costo_transporte_taxi_usd": itinerary.transport_cost_usd,
                "lunch_scheduled": itinerary.lunch_scheduled,
                "wheelchair_mode": itinerary.wheelchair_mode,
                "rain_mode": itinerary.rain_mode,
                "paradas": [
                    {
                        "orden": s.order,
                        "id": s.poi_id,
                        "nombre": s.name,
                        "llegada": s.arrival_time,
                        "salida": s.departure_time,
                        "traslado_modo": s.travel_mode,
                        "traslado_min": s.travel_min,
                        "visita_min": s.visit_min,
                        "interes": s.interest,
                        "entrada_usd": s.entry_cost_usd,
                        "taxi_usd": s.transport_cost_usd,
                        "es_almuerzo": s.is_lunch,
                        "notas": s.notes,
                    }
                    for s in itinerary.stops
                ],
                "paradas_reemplazadas": itinerary.replaced_stops,
                "descartados": [
                    {
                        "id": e.poi_id,
                        "nombre": e.name,
                        "interes": e.interest,
                        "motivo_codigo": e.reason_code,
                        "motivo": e.reason_text,
                    }
                    for e in itinerary.excluded
                ],
                "no_encontrados": unknown_notes,
                "advertencias": itinerary.warnings,
                "mapa_folium_url": f"{ctx.api_base_url}/sessions/{thread_id}/map/folium",
                "comparativa_solvers": [c.model_dump() for c in comparison],
            },
            ensure_ascii=False,
        )

    @tool
    def identificar_placa(image_id: str) -> str:
        """Identifica un atractivo patrimonial de Quito a partir del image_id de una foto subida
        por el usuario, usando Gemini con visión y cruzándolo con el catálogo oficial."""
        thread_id = get_active_thread_id()
        entry = ctx.store.get_image(thread_id, image_id)
        if entry is None:
            return json.dumps(
                {"ok": False, "error": f"No se encontró la imagen '{image_id}' en esta sesión."},
                ensure_ascii=False,
            )
        if ctx.vision_fn is None:
            return json.dumps(
                {
                    "ok": False,
                    "error": "El agente multimodal requiere GOOGLE_API_KEY configurada.",
                },
                ensure_ascii=False,
            )

        image_bytes, mime_type = entry
        extracted = ctx.vision_fn(image_bytes, mime_type)
        detected_name = str(extracted.get("nombre") or "").strip()
        matched = ctx.retriever.resolve_single_poi(detected_name)
        if matched is None and extracted.get("texto_transcrito"):
            resp = ctx.retriever.search_lugares(
                str(extracted["texto_transcrito"]), top_k=1, pointed_lookup=False
            )
            matched = resp.results[0].poi if resp.results else None

        if matched is not None:
            ctx.store.put_scores(thread_id, {matched.id: 0.92})

        return json.dumps(
            {
                "ok": True,
                "extracted": extracted,
                "matched_poi": (
                    {
                        "id": matched.id,
                        "nombre": matched.name,
                        "poi_type": matched.poi_type,
                        "lat": matched.lat,
                        "lon": matched.lon,
                        "duration_min": matched.duration_min,
                        "price_usd": matched.price_usd,
                        "horario": matched.schedule.raw_text,
                        "direccion": matched.address,
                    }
                    if matched is not None
                    else None
                ),
            },
            ensure_ascii=False,
        )

    @tool
    def registrar_itinerario(
        nombre_turista: str | None = None,
        fecha: str | None = None,
        hora_inicio: str | None = None,
        punto_inicio: str | None = None,
        numero_personas: int | None = None,
    ) -> str:
        """Registra la reserva del último itinerario planificado en registro_itinerarios.txt.
        Bloquea la reserva y devuelve exactamente qué falta si falta alguno de los 8 campos obligatorios (Guía §9)."""
        thread_id = get_active_thread_id()
        state = ctx.store.get(thread_id)
        it = state.last_itinerary

        stops_with_eta = (
            [f"{s.order}. {s.arrival_time} - {s.name} ({s.visit_min} min)" for s in it.stops]
            if it and it.stops
            else None
        )
        eff_date = fecha or (it.date_iso if it else None)
        eff_start_time = hora_inicio or (it.start_time if it else None)
        eff_start_point = punto_inicio or (it.start_name if it else None)
        eff_duration = it.used_min if it and it.used_min > 0 else None
        eff_cost = (
            round(it.entry_cost_usd_per_person * numero_personas, 2)
            if (it is not None and numero_personas is not None and numero_personas > 0)
            else (it.entry_cost_usd_per_person if it is not None else None)
        )

        req = ReservationRequest(
            tourist_name=nombre_turista,
            date=eff_date,
            start_time=eff_start_time,
            start_point=eff_start_point,
            num_people=numero_personas,
            stops_with_eta=stops_with_eta,
            total_duration_min=eff_duration,
            total_entry_cost_usd=eff_cost,
        )
        verdict = validate_reservation(req)
        if not verdict.valid:
            return json.dumps(
                {
                    "registered": False,
                    "missing_fields": verdict.missing_fields,
                    "message": (
                        "No se puede completar la reserva porque faltan los siguientes "
                        f"datos obligatorios (Guía §9): {', '.join(verdict.missing_fields)}."
                    ),
                },
                ensure_ascii=False,
            )

        assert it is not None and numero_personas is not None and eff_cost is not None
        timestamp = datetime.now().isoformat(timespec="seconds")
        record_id = f"RES-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        block = (
            f"\n{'=' * 60}\n"
            f"Reserva ID: {record_id}\n"
            f"Registrado: {timestamp}\n"
            f"Sesión: {thread_id}\n"
            f"Turista: {nombre_turista}\n"
            f"Fecha: {eff_date}\n"
            f"Hora de inicio: {eff_start_time}\n"
            f"Punto de inicio: {eff_start_point}\n"
            f"Personas: {numero_personas}\n"
            f"Duración total: {eff_duration:.1f} min\n"
            f"Costo total de entradas: USD {eff_cost:.2f} "
            f"(USD {it.entry_cost_usd_per_person:.2f} p/p)\n"
            f"Transporte/taxi referencial: USD {it.transport_cost_usd:.2f}\n"
            f"Paradas:\n"
            + "\n".join(f"  - {line}" for line in (stops_with_eta or []))
            + "\n"
        )

        ctx.reservations_path.parent.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(ctx.reservations_path) + ".lock")
        with lock, ctx.reservations_path.open("a", encoding="utf-8") as fh:
            fh.write(block)

        summary = {
            "record_id": record_id,
            "tourist_name": str(nombre_turista),
            "date": str(eff_date),
            "start_time": str(eff_start_time),
            "start_point": str(eff_start_point),
            "num_people": numero_personas,
            "total_duration_min": eff_duration,
            "total_entry_cost_usd": eff_cost,
            "transport_cost_usd": it.transport_cost_usd,
        }
        state.reservations.append(summary)

        return json.dumps(
            {
                "registered": True,
                "reservation": summary,
                "file": str(ctx.reservations_path.name),
            },
            ensure_ascii=False,
        )

    return [
        consultar_normativa,
        buscar_lugares,
        planificar_itinerario,
        identificar_placa,
        registrar_itinerario,
    ]
