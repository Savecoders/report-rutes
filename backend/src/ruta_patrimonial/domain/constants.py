"""Domain constants anchored to 01_Guia_Operativa_Visitas_Centro_Historico.txt."""

from __future__ import annotations

# Section 2: walking planning speeds
WALK_SPEED_FLAT_KMH: float = 3.5
WALK_SPEED_SLOPE_KMH: float = 2.5

# Section 5: minimum cosine similarity threshold for recommendations
MIN_INTEREST_THRESHOLD: float = 0.35

# Section 6: itinerary scheduling constraints
LUNCH_WINDOW_START_MIN: int = 13 * 60       # 13:00
LUNCH_WINDOW_END_MIN: int = 14 * 60 + 30    # 14:30
LUNCH_MIN_DURATION_MIN: int = 45
MAX_CONSECUTIVE_LARGE_MUSEUMS: int = 2

# Section 7: El Panecillo taxi connection from Plaza de Santo Domingo
PANECILLO_ID: str = "ATR-008"
SANTO_DOMINGO_PLAZA_ID: str = "ATR-150"
PLAZA_GRANDE_ID: str = "ATR-148"
MERCADO_CENTRAL_ID: str = "ATR-130"
MERCADO_SAN_FRANCISCO_ID: str = "ATR-131"
PANECILLO_TAXI_MINUTES: int = 10
PANECILLO_TAXI_USD_PER_TRIP: float = 3.0

# Spatial guard against silent nearest-node snapping of rural POIs outside the graph
GRAPH_BBOX_LAT_MIN: float = -0.236474
GRAPH_BBOX_LAT_MAX: float = -0.204120
GRAPH_BBOX_LON_MIN: float = -78.529187
GRAPH_BBOX_LON_MAX: float = -78.496820
MAX_GRAPH_SNAP_METERS: float = 200.0

# Retrieval & disambiguation defaults
DISAMBIGUATION_DELTA: float = 0.04
NORMATIVA_MIN_SIMILARITY: float = 0.38
DEFAULT_NORMATIVA_TOP_K: int = 4
DEFAULT_LUGARES_TOP_K: int = 12
EXACT_SOLVER_MAX_CANDIDATES: int = 10

WEEKDAY_NAMES_ES: dict[int, str] = {
    0: "lunes",
    1: "martes",
    2: "miércoles",
    3: "jueves",
    4: "viernes",
    5: "sábado",
    6: "domingo",
}
