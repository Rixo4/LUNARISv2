"""Deterministic 4/8-neighbor A* planner on metric grid with no diagonal corner cutting (Task 18)."""
from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from science.mission.rover.cost_grid import RoverCostSurface
from science.mission.rover.traversability import RoverTraversabilityGrid

_MOVES_4: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
_MOVES_8: tuple[tuple[int, int], ...] = (
    (-1, 0),
    (1, 0),
    (0, -1),
    (0, 1),
    (-1, -1),
    (-1, 1),
    (1, -1),
    (1, 1),
)


@dataclass(frozen=True)
class AStarGridPathResult:
    """Grid pathfinding output with admissible metric g-cost, node expansions & runtime."""

    found: bool
    cell_path: list[tuple[int, int]]  # list of (row, col)
    total_cost: float | None
    expanded_nodes: int
    runtime_ms: float
    termination_reason: str


def run_astar_on_grid(
    trav: RoverTraversabilityGrid,
    cost_surface: RoverCostSurface,
    *,
    start_rc: tuple[int, int],
    goal_rc: tuple[int, int],
    cell_size_x_m: float,
    cell_size_y_m: float,
    connectivity: int = 8,
    max_expansions: int = 500_000,
    use_zero_heuristic_dijkstra: bool = False,
    cancel_token: Any | None = None,
) -> AStarGridPathResult:
    """Optimal deterministic A* (or Dijkstra baseline when `use_zero_heuristic_dijkstra=True`).

    Strictly forbids diagonal corner-cutting: moving from `(r, c)` to `(r+dr, c+dc)`
    requires BOTH `(r+dr, c)` and `(r, c+dc)` to be traversable.
    """
    t0 = time.perf_counter()
    h, w = trav.traversable_mask.shape
    sr, sc = start_rc
    gr, gc = goal_rc
    mask = trav.traversable_mask
    mult = cost_surface.cost_per_meter
    min_mult = float(cost_surface.min_traversable_multiplier)

    if not (0 <= sr < h and 0 <= sc < w) or not mask[sr, sc]:
        return AStarGridPathResult(False, [], None, 0, (time.perf_counter() - t0) * 1000.0, "start_blocked")
    if not (0 <= gr < h and 0 <= gc < w) or not mask[gr, gc]:
        return AStarGridPathResult(False, [], None, 0, (time.perf_counter() - t0) * 1000.0, "goal_blocked")
    if (sr, sc) == (gr, gc):
        return AStarGridPathResult(True, [(sr, sc)], 0.0, 1, (time.perf_counter() - t0) * 1000.0, "trivial_same_cell")

    moves = _MOVES_8 if connectivity == 8 else _MOVES_4
    diag_dist = math.hypot(cell_size_x_m, cell_size_y_m)

    def _heuristic(r: int, c: int) -> float:
        if use_zero_heuristic_dijkstra:
            return 0.0
        dx = abs(c - gc) * cell_size_x_m
        dy = abs(r - gr) * cell_size_y_m
        if connectivity == 4:
            return (dx + dy) * min_mult
        # Exact Euclidean distance scaled by min cost multiplier >= 1.0 (strictly admissible!)
        return math.hypot(dx, dy) * min_mult

    g_score = np.full((h, w), np.inf, dtype=np.float64)
    g_score[sr, sc] = 0.0
    parent: dict[tuple[int, int], tuple[int, int]] = {}
    closed = np.zeros((h, w), dtype=bool)

    counter = 0
    heap: list[tuple[float, float, int, int, int]] = [(_heuristic(sr, sc), 0.0, counter, sr, sc)]
    expanded = 0

    while heap:
        if cancel_token is not None and (expanded % 2000 == 0):
            cancel_token.check()
        f_cur, g_cur, _, r, c = heapq.heappop(heap)
        if closed[r, c]:
            continue
        closed[r, c] = True
        expanded += 1

        if (r, c) == (gr, gc):
            path: list[tuple[int, int]] = [(r, c)]
            cur = (r, c)
            while cur in parent:
                cur = parent[cur]
                path.append(cur)
            path.reverse()
            return AStarGridPathResult(
                True,
                path,
                float(g_cur),
                expanded,
                round((time.perf_counter() - t0) * 1000.0, 3),
                "path_found",
            )

        if expanded >= max_expansions:
            return AStarGridPathResult(
                False, [], None, expanded, round((time.perf_counter() - t0) * 1000.0, 3), "max_expansions_reached"
            )

        m_cur = float(mult[r, c])
        for dr, dc in moves:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < h and 0 <= nc < w):
                continue
            if closed[nr, nc] or not mask[nr, nc]:
                continue
            # Prevent diagonal corner-cutting across blocked obstacles or corners!
            if dr != 0 and dc != 0:
                if not (mask[r + dr, c] and mask[r, c + dc]):
                    continue
                step_dist = diag_dist
            else:
                step_dist = cell_size_y_m if dr != 0 else cell_size_x_m

            step_cost = step_dist * 0.5 * (m_cur + float(mult[nr, nc]))
            tentative_g = g_cur + step_cost
            if tentative_g + 1e-12 < g_score[nr, nc]:
                g_score[nr, nc] = tentative_g
                parent[(nr, nc)] = (r, c)
                counter += 1
                heapq.heappush(heap, (tentative_g + _heuristic(nr, nc), tentative_g, counter, nr, nc))

    return AStarGridPathResult(
        False,
        [],
        None,
        expanded,
        round((time.perf_counter() - t0) * 1000.0, 3),
        "disconnected_traversability_graph",
    )
