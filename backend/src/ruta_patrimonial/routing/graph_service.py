"""In-memory catalog, 48x48 travel matrices, El Panecillo taxi rules, and polyline lookup."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import networkx as nx
import numpy as np

from ruta_patrimonial.domain.constants import (
    PANECILLO_ID,
    PANECILLO_TAXI_MINUTES,
    PANECILLO_TAXI_USD_PER_TRIP,
    SANTO_DOMINGO_PLAZA_ID,
    WALK_SPEED_FLAT_KMH,
)
from ruta_patrimonial.domain.models import PoiRecord, RouteSegment
from ruta_patrimonial.ingestion.fichas_parser import load_catalog_json
from ruta_patrimonial.ingestion.graph_precompute import (
    _to_min_digraph,
    build_weighted_subgraphs,
    haversine_m,
)


@dataclass(frozen=True, slots=True)
class TravelLeg:
    travel_min: float
    distance_m: float
    travel_mode: Literal["walk", "taxi"]
    transport_cost_usd: float = 0.0
    taxi_trips: int = 0


class GraphService:
    """Fast lookup service backed by precomputed 48x48 matrices + optional OSMnx graphs."""

    def __init__(
        self,
        catalog: list[PoiRecord],
        poi_ids: list[str],
        dist_std: np.ndarray,
        time_std: np.ndarray,
        dist_wheelchair: np.ndarray,
        time_wheelchair: np.ndarray,
        g_std: nx.MultiDiGraph | None = None,
        g_wheel: nx.MultiDiGraph | None = None,
        graph_stats: dict[str, int] | None = None,
    ) -> None:
        self.catalog = catalog
        self._by_id: dict[str, PoiRecord] = {p.id: p for p in catalog}
        self._idx: dict[str, int] = {pid: i for i, pid in enumerate(poi_ids)}
        self.matrix_poi_ids = poi_ids
        self.dist_std = dist_std
        self.time_std = time_std
        self.dist_wheelchair = dist_wheelchair
        self.time_wheelchair = time_wheelchair
        self.g_std = g_std
        self.g_wheel = g_wheel
        self._dg_std: nx.DiGraph | None = _to_min_digraph(g_std, "travel_min") if g_std else None
        self._dg_wheel: nx.DiGraph | None = (
            _to_min_digraph(g_wheel, "travel_min") if g_wheel else None
        )
        self.graph_stats = graph_stats or {}

    @classmethod
    def from_derived(
        cls,
        catalog_path: Path,
        matrices_path: Path,
        graph_path: Path | None = None,
    ) -> GraphService:
        """Load derived catalog JSON, 48x48 NPZ matrices, and optionally the GraphML network."""
        catalog = load_catalog_json(catalog_path)
        npz = np.load(matrices_path, allow_pickle=False)
        poi_ids = [str(x) for x in npz["poi_ids"].tolist()]

        g_std = None
        g_wheel = None
        stats: dict[str, int] = {}
        if graph_path is not None and graph_path.exists():
            g_std, g_wheel, stats = build_weighted_subgraphs(graph_path)

        return cls(
            catalog=catalog,
            poi_ids=poi_ids,
            dist_std=npz["dist_std"],
            time_std=npz["time_std"],
            dist_wheelchair=npz["dist_wheelchair"],
            time_wheelchair=npz["time_wheelchair"],
            g_std=g_std,
            g_wheel=g_wheel,
            graph_stats=stats,
        )

    def get_poi(self, poi_id: str) -> PoiRecord | None:
        return self._by_id.get(poi_id)

    def has_matrix_entry(self, poi_id: str) -> bool:
        return poi_id in self._idx

    def _raw_walk(self, from_id: str, to_id: str, wheelchair: bool) -> tuple[float, float]:
        if from_id == to_id:
            return 0.0, 0.0
        i = self._idx[from_id]
        j = self._idx[to_id]
        if wheelchair:
            return float(self.time_wheelchair[i, j]), float(self.dist_wheelchair[i, j])
        return float(self.time_std[i, j]), float(self.dist_std[i, j])

    def travel_between(self, from_id: str, to_id: str, wheelchair: bool = False) -> TravelLeg:
        """Return travel time, distance, mode, and taxi cost (applying Guide §7 El Panecillo)."""
        if from_id == to_id:
            return TravelLeg(travel_min=0.0, distance_m=0.0, travel_mode="walk")

        # Going UP to El Panecillo: walk from origin to Plaza Santo Domingo + 10 min taxi ($3)
        if to_id == PANECILLO_ID and from_id != PANECILLO_ID:
            walk_min, walk_m = self._raw_walk(from_id, SANTO_DOMINGO_PLAZA_ID, wheelchair)
            return TravelLeg(
                travel_min=round(walk_min + PANECILLO_TAXI_MINUTES, 2),
                distance_m=round(walk_m, 1),
                travel_mode="taxi",
                transport_cost_usd=PANECILLO_TAXI_USD_PER_TRIP,
                taxi_trips=1,
            )

        # Coming DOWN from El Panecillo: 10 min taxi ($3) to Plaza Santo Domingo + walk to dest
        if from_id == PANECILLO_ID and to_id != PANECILLO_ID:
            walk_min, walk_m = self._raw_walk(SANTO_DOMINGO_PLAZA_ID, to_id, wheelchair)
            return TravelLeg(
                travel_min=round(PANECILLO_TAXI_MINUTES + walk_min, 2),
                distance_m=round(walk_m, 1),
                travel_mode="taxi",
                transport_cost_usd=PANECILLO_TAXI_USD_PER_TRIP,
                taxi_trips=1,
            )

        walk_min, walk_m = self._raw_walk(from_id, to_id, wheelchair)
        return TravelLeg(
            travel_min=round(walk_min, 2),
            distance_m=round(walk_m, 1),
            travel_mode="walk",
        )

    def nearest_in_bbox_poi(self, lat: float, lon: float) -> tuple[PoiRecord, float]:
        """Find closest in-BBox POI to an arbitrary coordinate inside Quito."""
        best_poi: PoiRecord | None = None
        best_d = float("inf")
        for pid in self.matrix_poi_ids:
            poi = self._by_id[pid]
            d = haversine_m(lat, lon, poi.lat, poi.lon)
            if d < best_d:
                best_d = d
                best_poi = poi
        assert best_poi is not None
        return best_poi, best_d

    def travel_from_coords(
        self,
        lat: float,
        lon: float,
        to_id: str,
        wheelchair: bool = False,
    ) -> TravelLeg:
        """Estimate travel from arbitrary coordinates inside the graph BBox to a matrix POI."""
        anchor, extra_m = self.nearest_in_bbox_poi(lat, lon)
        extra_min = extra_m / ((WALK_SPEED_FLAT_KMH * 1000.0) / 60.0)
        base_leg = self.travel_between(anchor.id, to_id, wheelchair=wheelchair)
        return TravelLeg(
            travel_min=round(base_leg.travel_min + extra_min, 2),
            distance_m=round(base_leg.distance_m + extra_m, 1),
            travel_mode=base_leg.travel_mode,
            transport_cost_usd=base_leg.transport_cost_usd,
            taxi_trips=base_leg.taxi_trips,
        )

    def _walk_coords(self, from_id: str, to_id: str, wheelchair: bool) -> list[list[float]]:
        """Reconstruct street-node polyline [[lat, lon], ...] between two matrix POIs."""
        p_from = self._by_id[from_id]
        p_to = self._by_id[to_id]
        if from_id == to_id:
            return [[p_from.lat, p_from.lon]]

        graph = self.g_wheel if wheelchair else self.g_std
        dg = self._dg_wheel if wheelchair else self._dg_std
        n_from = p_from.wheelchair_node_id if wheelchair else p_from.nearest_node_id
        n_to = p_to.wheelchair_node_id if wheelchair else p_to.nearest_node_id

        if graph is None or dg is None or n_from is None or n_to is None:
            return [[p_from.lat, p_from.lon], [p_to.lat, p_to.lon]]

        try:
            node_path = nx.shortest_path(dg, n_from, n_to, weight="travel_min")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return [[p_from.lat, p_from.lon], [p_to.lat, p_to.lon]]

        coords: list[list[float]] = [[p_from.lat, p_from.lon]]
        for nid in node_path:
            nd = graph.nodes[nid]
            coords.append([round(float(nd["y"]), 6), round(float(nd["x"]), 6)])
        coords.append([p_to.lat, p_to.lon])
        return coords

    def build_segments(
        self,
        from_id: str,
        to_id: str,
        wheelchair: bool = False,
    ) -> list[RouteSegment]:
        """Build 1 or 2 RouteSegments (splitting walk + taxi for El Panecillo legs)."""
        p_from = self._by_id[from_id]
        p_to = self._by_id[to_id]
        sd = self._by_id[SANTO_DOMINGO_PLAZA_ID]

        if to_id == PANECILLO_ID and from_id != PANECILLO_ID:
            segs: list[RouteSegment] = []
            if from_id != SANTO_DOMINGO_PLAZA_ID:
                wm, wd = self._raw_walk(from_id, SANTO_DOMINGO_PLAZA_ID, wheelchair)
                segs.append(
                    RouteSegment(
                        from_name=p_from.name,
                        to_name=sd.name,
                        travel_mode="walk",
                        distance_m=round(wd, 1),
                        travel_min=round(wm, 2),
                        coords=self._walk_coords(from_id, SANTO_DOMINGO_PLAZA_ID, wheelchair),
                    )
                )
            segs.append(
                RouteSegment(
                    from_name=sd.name,
                    to_name=p_to.name,
                    travel_mode="taxi",
                    distance_m=round(haversine_m(sd.lat, sd.lon, p_to.lat, p_to.lon), 1),
                    travel_min=float(PANECILLO_TAXI_MINUTES),
                    coords=[[sd.lat, sd.lon], [p_to.lat, p_to.lon]],
                )
            )
            return segs

        if from_id == PANECILLO_ID and to_id != PANECILLO_ID:
            segs = [
                RouteSegment(
                    from_name=p_from.name,
                    to_name=sd.name,
                    travel_mode="taxi",
                    distance_m=round(haversine_m(p_from.lat, p_from.lon, sd.lat, sd.lon), 1),
                    travel_min=float(PANECILLO_TAXI_MINUTES),
                    coords=[[p_from.lat, p_from.lon], [sd.lat, sd.lon]],
                )
            ]
            if to_id != SANTO_DOMINGO_PLAZA_ID:
                wm, wd = self._raw_walk(SANTO_DOMINGO_PLAZA_ID, to_id, wheelchair)
                segs.append(
                    RouteSegment(
                        from_name=sd.name,
                        to_name=p_to.name,
                        travel_mode="walk",
                        distance_m=round(wd, 1),
                        travel_min=round(wm, 2),
                        coords=self._walk_coords(SANTO_DOMINGO_PLAZA_ID, to_id, wheelchair),
                    )
                )
            return segs

        wm, wd = self._raw_walk(from_id, to_id, wheelchair)
        return [
            RouteSegment(
                from_name=p_from.name,
                to_name=p_to.name,
                travel_mode="walk",
                distance_m=round(wd, 1),
                travel_min=round(wm, 2),
                coords=self._walk_coords(from_id, to_id, wheelchair),
            )
        ]
