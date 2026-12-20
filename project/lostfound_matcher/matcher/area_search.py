"""Area graph search using permitted pathfinding algorithms: BFS and A* Search.

Builds a connected undirected graph over the Islamabad / Rawalpindi area centroids
in `matcher.areas` so the application can:
  - find the fewest-hop path (Breadth-First Search / BFS)
  - find the shortest-distance path (A* Search with Haversine heuristic)
  - expand nearby search rings hop-by-hop from any area (BFS)
"""
from __future__ import annotations

import heapq
from collections import deque
from typing import Any, Optional

from .areas import AREAS, haversine_km


def build_area_graph(max_edge_km: float = 6.0, min_neighbors: int = 2) -> dict[str, list[tuple[str, float]]]:
    """Construct a connected undirected weighted graph over AREAS."""
    names = sorted(AREAS.keys())
    adj: dict[str, dict[str, float]] = {n: {} for n in names}

    for i, a in enumerate(names):
        dists = sorted(
            (haversine_km(AREAS[a], AREAS[b]), b)
            for b in names
            if b != a
        )
        # Connect to neighbors within max_edge_km, and at least min_neighbors closest
        for idx, (d, b) in enumerate(dists):
            if d <= max_edge_km or idx < min_neighbors:
                adj[a][b] = round(float(d), 3)
                adj[b][a] = round(float(d), 3)

    # Ensure global connectivity (bridge any disconnected components via closest pair)
    while True:
        visited = set()
        queue = deque([names[0]])
        visited.add(names[0])
        while queue:
            cur = queue.popleft()
            for nb in adj[cur]:
                if nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        if len(visited) == len(names):
            break
        unvisited = [n for n in names if n not in visited]
        best_pair = min(
            (haversine_km(AREAS[u], AREAS[v]), u, v)
            for u in visited
            for v in unvisited
        )
        d, u, v = best_pair
        adj[u][v] = round(float(d), 3)
        adj[v][u] = round(float(d), 3)

    return {
        node: sorted(nbs.items(), key=lambda item: (item[1], item[0]))
        for node, nbs in adj.items()
    }


AREA_GRAPH = build_area_graph()


def bfs_path(start: str, goal: str, graph: Optional[dict[str, list[tuple[str, float]]]] = None) -> dict[str, Any]:
    """Breadth-First Search: fewest-hop path between start and goal areas."""
    g = AREA_GRAPH if graph is None else graph
    if start not in g or goal not in g:
        raise ValueError(f"Unknown area(s): {start!r}, {goal!r}")
    if start == goal:
        return {
            "algorithm": "BFS",
            "start": start,
            "goal": goal,
            "path": [start],
            "hops": 0,
            "total_km": 0.0,
            "straight_line_km": 0.0,
            "nodes_explored": 1,
            "explored_order": [start],
        }

    queue = deque([[start]])
    visited = {start}
    explored_order = [start]

    while queue:
        path = queue.popleft()
        cur = path[-1]
        for nb, _dist in g[cur]:
            if nb in visited:
                continue
            new_path = path + [nb]
            explored_order.append(nb)
            if nb == goal:
                total_km = sum(
                    haversine_km(AREAS[new_path[i]], AREAS[new_path[i + 1]])
                    for i in range(len(new_path) - 1)
                )
                return {
                    "algorithm": "BFS",
                    "start": start,
                    "goal": goal,
                    "path": new_path,
                    "hops": len(new_path) - 1,
                    "total_km": round(float(total_km), 2),
                    "straight_line_km": round(float(haversine_km(AREAS[start], AREAS[goal])), 2),
                    "nodes_explored": len(explored_order),
                    "explored_order": explored_order,
                }
            visited.add(nb)
            queue.append(new_path)

    return {
        "algorithm": "BFS",
        "start": start,
        "goal": goal,
        "path": [],
        "hops": None,
        "total_km": None,
        "straight_line_km": round(float(haversine_km(AREAS[start], AREAS[goal])), 2),
        "nodes_explored": len(explored_order),
        "explored_order": explored_order,
    }


def astar_path(start: str, goal: str, graph: Optional[dict[str, list[tuple[str, float]]]] = None) -> dict[str, Any]:
    """A* Search: optimal shortest-distance path using Haversine heuristic."""
    g = AREA_GRAPH if graph is None else graph
    if start not in g or goal not in g:
        raise ValueError(f"Unknown area(s): {start!r}, {goal!r}")
    if start == goal:
        return {
            "algorithm": "A*",
            "start": start,
            "goal": goal,
            "path": [start],
            "hops": 0,
            "total_km": 0.0,
            "straight_line_km": 0.0,
            "nodes_explored": 1,
            "explored_order": [start],
        }

    # Priority queue entries: (f_score, g_score, node, path)
    h0 = haversine_km(AREAS[start], AREAS[goal])
    heap: list[tuple[float, float, str, list[str]]] = [(h0, 0.0, start, [start])]
    best_g: dict[str, float] = {start: 0.0}
    closed: set[str] = set()
    explored_order: list[str] = []

    while heap:
        _f, g_cur, cur, path = heapq.heappop(heap)
        if cur in closed:
            continue
        closed.add(cur)
        explored_order.append(cur)
        if cur == goal:
            return {
                "algorithm": "A*",
                "start": start,
                "goal": goal,
                "path": path,
                "hops": len(path) - 1,
                "total_km": round(float(g_cur), 2),
                "straight_line_km": round(float(h0), 2),
                "nodes_explored": len(explored_order),
                "explored_order": explored_order,
            }
        for nb, edge_km in g[cur]:
            if nb in closed:
                continue
            tentative_g = g_cur + edge_km
            if tentative_g < best_g.get(nb, float("inf")):
                best_g[nb] = tentative_g
                h_nb = haversine_km(AREAS[nb], AREAS[goal])
                heapq.heappush(heap, (tentative_g + h_nb, tentative_g, nb, path + [nb]))

    return {
        "algorithm": "A*",
        "start": start,
        "goal": goal,
        "path": [],
        "hops": None,
        "total_km": None,
        "straight_line_km": round(float(h0), 2),
        "nodes_explored": len(explored_order),
        "explored_order": explored_order,
    }


def bfs_nearby_rings(
    start: str,
    max_hops: int = 2,
    graph: Optional[dict[str, list[tuple[str, float]]]] = None,
) -> list[dict[str, Any]]:
    """Expand outward from `start` using BFS, grouping areas by hop ring."""
    g = AREA_GRAPH if graph is None else graph
    if start not in g:
        raise ValueError(f"Unknown area: {start!r}")
    max_hops = max(0, min(int(max_hops), 6))

    visited = {start: 0}
    queue = deque([(start, 0)])
    while queue:
        cur, depth = queue.popleft()
        if depth >= max_hops:
            continue
        for nb, _dist in g[cur]:
            if nb not in visited:
                visited[nb] = depth + 1
                queue.append((nb, depth + 1))

    rings: dict[int, list[dict[str, Any]]] = {h: [] for h in range(max_hops + 1)}
    for area, hop in visited.items():
        rings[hop].append({
            "area": area,
            "hop": hop,
            "straight_line_km": round(float(haversine_km(AREAS[start], AREAS[area])), 2),
        })
    return [
        {
            "hop": h,
            "areas": sorted(rings[h], key=lambda item: (item["straight_line_km"], item["area"])),
        }
        for h in range(max_hops + 1)
        if rings[h]
    ]


def graph_payload() -> dict[str, Any]:
    """Serializable node + edge representation for the interactive SVG map."""
    nodes = [
        {"id": name, "lat": lat, "lon": lon}
        for name, (lat, lon) in sorted(AREAS.items())
    ]
    seen: set[tuple[str, str]] = set()
    edges = []
    for u, nbs in AREA_GRAPH.items():
        for v, d in nbs:
            key = (u, v) if u < v else (v, u)
            if key in seen:
                continue
            seen.add(key)
            edges.append({"source": key[0], "target": key[1], "distance_km": round(float(d), 2)})
    return {"nodes": nodes, "edges": edges}
