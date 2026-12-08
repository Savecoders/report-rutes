"""Thread-scoped session store preventing LLM rounding/hallucination of POI metadata."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from ruta_patrimonial.domain.models import ItineraryResult, SolverSummary

_ACTIVE_THREAD_ID: ContextVar[str] = ContextVar("ruta_patrimonial_thread_id", default="default")


def get_active_thread_id() -> str:
    """Return the thread_id currently bound to this async task / thread."""
    return _ACTIVE_THREAD_ID.get()


@contextmanager
def bind_thread_id(thread_id: str) -> Iterator[None]:
    """Bind a thread_id safely for the duration of a tool/agent invocation."""
    token = _ACTIVE_THREAD_ID.set(thread_id)
    try:
        yield
    finally:
        _ACTIVE_THREAD_ID.reset(token)


@dataclass(slots=True)
class SessionState:
    thread_id: str
    scores_by_poi: dict[str, float] = field(default_factory=dict)
    excluded_categories: list[str] = field(default_factory=list)
    wheelchair_mode: bool = False
    rain_mode: bool = False
    last_itinerary: ItineraryResult | None = None
    last_geojson: dict[str, Any] | None = None
    folium_html: str | None = None
    comparison: list[SolverSummary] = field(default_factory=list)
    images: dict[str, tuple[bytes, str]] = field(default_factory=dict)
    pending_disambiguation: list[dict[str, Any]] = field(default_factory=list)
    reservations: list[dict[str, Any]] = field(default_factory=list)


class SessionCatalogStore:
    """Thread-safe registry holding deterministic artifacts per conversation thread_id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionState] = {}

    def get(self, thread_id: str) -> SessionState:
        with self._lock:
            state = self._sessions.get(thread_id)
            if state is None:
                state = SessionState(thread_id=thread_id)
                self._sessions[thread_id] = state
            return state

    def put_scores(self, thread_id: str, scores: dict[str, float]) -> None:
        state = self.get(thread_id)
        with self._lock:
            for poi_id, score in scores.items():
                prev = state.scores_by_poi.get(poi_id, 0.0)
                state.scores_by_poi[poi_id] = max(prev, round(float(score), 4))

    def put_image(self, thread_id: str, data: bytes, mime_type: str) -> str:
        image_id = f"img-{uuid.uuid4().hex[:10]}"
        state = self.get(thread_id)
        with self._lock:
            # Keep last 5 images per session to bound memory usage
            if len(state.images) >= 5:
                oldest = next(iter(state.images))
                del state.images[oldest]
            state.images[image_id] = (data, mime_type)
        return image_id

    def get_image(self, thread_id: str, image_id: str) -> tuple[bytes, str] | None:
        state = self.get(thread_id)
        with self._lock:
            return state.images.get(image_id)

    def reset_thread(self, thread_id: str) -> None:
        with self._lock:
            self._sessions.pop(thread_id, None)
