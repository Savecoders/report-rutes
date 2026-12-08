"""Pedestrian graph filtering (standard & wheelchair) and 48x48 Dijkstra precomputation."""

from __future__ import annotations

import ast
import math
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np
import osmnx as ox

from ruta_patrimonial.domain.constants import (
    MAX_GRAPH_SNAP_METERS,
    WALK_SPEED_FLAT_KMH,
    WALK_SPEED_SLOPE_KMH,
)
from ruta_patrimonial.domain.models import PoiRecord
from ruta_patrimonial.ingestion.overrides import SLOPE_ZONES

_EARTH_RADIUS_M = 6_371_000.0
_LA_RONDA_KEYWORDS = ("la ronda", "juan de dios morales", "morales")


def _unpack_tokens(attr: Any) -> list[str]:
    """Normalize OSM attributes that may be scalars, lists, or stringified Python lists."""
    if attr is None:
        return []
    if isinstance(attr, (list, tuple, set)):
        out: list[str] = []
        for item in attr:
            out.extend(_unpack_tokens(item))
        return out
    text = str(attr).strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, (list, tuple, set)):
                return [str(v).strip().lower() for v in parsed if str(v).strip()]
        except (ValueError, SyntaxError):
            pass
    return [text.lower()]


def edge_has_steps(highway_attr: Any) -> bool:
    """Return True if an OSM edge highway attribute contains 'steps'."""
    return "steps" in _unpack_tokens(highway_attr)


def edge_is_accessible(access_attr: Any) -> bool:
    """Return False if an OSM edge explicitly restricts public access ('no' / 'private')."""
    tokens = _unpack_tokens(access_attr)
    return not any(t in {"no", "private"} for t in tokens)


def edge_is_la_ronda(name_attr: Any) -> bool:
    """Return True for Calle La Ronda (avoided for wheelchair itineraries per Rec §6)."""
    tokens = _unpack_tokens(name_attr)
    return any(kw in token for token in tokens for kw in _LA_RONDA_KEYWORDS)


def is_in_slope_zone(lat: float, lon: float) -> bool:
    """Heuristic lookup for Guide §2 sloped areas (Panecillo, San Juan, Loma Grande, Itchimbía)."""
    return any(
        lat_min <= lat <= lat_max and lon_min <= lon <= lon_max
        for lat_min, lat_max, lon_min, lon_max, _ in SLOPE_ZONES
    )


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two WGS84 coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def build_weighted_subgraphs(
    graph_path: Path,
) -> tuple[nx.MultiDiGraph, nx.MultiDiGraph, dict[str, int]]:
    """Load GraphML once and derive weighted standard & wheelchair pedestrian MultiDiGraphs."""
    raw_graph: nx.MultiDiGraph = ox.load_graphml(graph_path)

    g_std = nx.MultiDiGraph(crs=raw_graph.graph.get("crs", "epsg:4326"))
    g_wheel = nx.MultiDiGraph(crs=raw_graph.graph.get("crs", "epsg:4326"))

    for node_id, data in raw_graph.nodes(data=True):
        y, x = float(data["y"]), float(data["x"])
        g_std.add_node(node_id, y=y, x=x)
        g_wheel.add_node(node_id, y=y, x=x)

    stats = {
        "raw_nodes": raw_graph.number_of_nodes(),
        "raw_edges": raw_graph.number_of_edges(),
        "dropped_access_no": 0,
        "dropped_steps": 0,
        "dropped_la_ronda": 0,
    }

    flat_m_per_min = (WALK_SPEED_FLAT_KMH * 1000.0) / 60.0
    slope_m_per_min = (WALK_SPEED_SLOPE_KMH * 1000.0) / 60.0

    for u, v, k, data in raw_graph.edges(keys=True, data=True):
        if u == v:
            continue
        if not edge_is_accessible(data.get("access")):
            stats["dropped_access_no"] += 1
            continue

        length_m = float(data.get("length", 0.0))
        mid_lat = 0.5 * (g_std.nodes[u]["y"] + g_std.nodes[v]["y"])
        mid_lon = 0.5 * (g_std.nodes[u]["x"] + g_std.nodes[v]["x"])
        sloped = is_in_slope_zone(mid_lat, mid_lon)
        speed = slope_m_per_min if sloped else flat_m_per_min
        travel_min = length_m / speed

        edge_attrs = {
            "length": length_m,
            "travel_min": travel_min,
            "sloped": sloped,
            "name": str(data.get("name", "")) if data.get("name") else "",
        }
        g_std.add_edge(u, v, key=k, **edge_attrs)

        if edge_has_steps(data.get("highway")):
            stats["dropped_steps"] += 1
            continue
        if edge_is_la_ronda(data.get("name")):
            stats["dropped_la_ronda"] += 1
            continue
        g_wheel.add_edge(u, v, key=k, **edge_attrs)

    # Keep the largest strongly connected component of each graph so snapped points always connect
    std_scc = max(nx.strongly_connected_components(g_std), key=len)
    wheel_scc = max(nx.strongly_connected_components(g_wheel), key=len)
    g_std = g_std.subgraph(std_scc).copy()
    g_wheel = g_wheel.subgraph(wheel_scc).copy()

    stats["std_nodes"] = g_std.number_of_nodes()
    stats["std_edges"] = g_std.number_of_edges()
    stats["wheel_nodes"] = g_wheel.number_of_nodes()
    stats["wheel_edges"] = g_wheel.number_of_edges()
    return g_std, g_wheel, stats


def _nearest_node_with_haversine(graph: nx.MultiDiGraph, lat: float, lon: float) -> tuple[int, float]:
    """Find nearest graph node using exact haversine distance in meters."""
    best_node = -1
    best_dist = float("inf")
    for nid, data in graph.nodes(data=True):
        d = haversine_m(lat, lon, float(data["y"]), float(data["x"]))
        if d < best_dist:
            best_dist = d
            best_node = int(nid)
    return best_node, best_dist


def _to_min_digraph(graph: nx.MultiDiGraph, weight: str) -> nx.DiGraph:
    """Collapse parallel edges keeping the minimum edge weight for fast Dijkstra."""
    dg = nx.DiGraph()
    for u, v, data in graph.edges(data=True):
        w = float(data[weight])
        length = float(data["length"])
        prev = dg.get_edge_data(u, v)
        if prev is None or w < prev[weight]:
            dg.add_edge(u, v, travel_min=float(data["travel_min"]), length=length)
    return dg


def precompute_matrices(
    graph_path: Path,
    records: list[PoiRecord],
    output_npz: Path,
) -> tuple[list[PoiRecord], dict[str, int]]:
    """Snap in-BBox POIs, update node metadata, and save 48x48 distance/time matrices."""
    g_std, g_wheel, stats = build_weighted_subgraphs(graph_path)
    in_bbox = [r for r in records if r.in_graph_bbox]
    n = len(in_bbox)

    poi_ids = np.array([r.id for r in in_bbox], dtype="<U16")
    std_nodes: list[int] = []
    wheel_nodes: list[int] = []

    for r in in_bbox:
        nid, dist_m = _nearest_node_with_haversine(g_std, r.lat, r.lon)
        r.nearest_node_id = nid
        r.snap_distance_m = round(dist_m, 2)
        std_nodes.append(nid)

        wnid, wdist_m = _nearest_node_with_haversine(g_wheel, r.lat, r.lon)
        if wdist_m <= MAX_GRAPH_SNAP_METERS:
            r.wheelchair_node_id = wnid
            r.wheelchair_reachable = True
        else:
            r.wheelchair_node_id = None
            r.wheelchair_reachable = False
        wheel_nodes.append(wnid)

    dg_std_time = _to_min_digraph(g_std, "travel_min")
    dg_wheel_time = _to_min_digraph(g_wheel, "travel_min")

    dist_std = np.full((n, n), np.inf, dtype=np.float64)
    time_std = np.full((n, n), np.inf, dtype=np.float64)
    dist_wheel = np.full((n, n), np.inf, dtype=np.float64)
    time_wheel = np.full((n, n), np.inf, dtype=np.float64)

    for i in range(n):
        src = std_nodes[i]
        times, paths = nx.single_source_dijkstra(dg_std_time, src, weight="travel_min")
        for j in range(n):
            dst = std_nodes[j]
            if dst in times:
                time_std[i, j] = round(times[dst], 3)
                path = paths[dst]
                dist_std[i, j] = round(
                    sum(dg_std_time[path[k]][path[k + 1]]["length"] for k in range(len(path) - 1)),
                    2,
                )

        if in_bbox[i].wheelchair_reachable and in_bbox[i].wheelchair_node_id is not None:
            wsrc = in_bbox[i].wheelchair_node_id
            wtimes, wpaths = nx.single_source_dijkstra(dg_wheel_time, wsrc, weight="travel_min")
            for j in range(n):
                wdst = in_bbox[j].wheelchair_node_id
                if in_bbox[j].wheelchair_reachable and wdst is not None and wdst in wtimes:
                    time_wheel[i, j] = round(wtimes[wdst], 3)
                    wpath = wpaths[wdst]
                    dist_wheel[i, j] = round(
                        sum(
                            dg_wheel_time[wpath[k]][wpath[k + 1]]["length"]
                            for k in range(len(wpath) - 1)
                        ),
                        2,
                    )

    output_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_npz,
        poi_ids=poi_ids,
        dist_std=dist_std,
        time_std=time_std,
        dist_wheelchair=dist_wheel,
        time_wheelchair=time_wheel,
    )
    return records, stats
