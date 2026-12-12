"""End-to-end Stage 06C LUNARIS PATHFINDER pipeline, abstention & caching (Tasks 15–21)."""
from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from collections import deque
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from shapely.geometry import LineString

from science.mission.compatibility import assess_rover_mission_gate
from science.mission.contracts import RoverRouteResult
from science.mission.evidence import MissionEvidenceBundle, assemble_mission_evidence_from_session
from science.mission.profiles import RoverProfile
from science.mission.rover.astar import run_astar_on_grid
from science.mission.rover.cost_grid import build_rover_cost_surface
from science.mission.rover.obstacle_inflation import build_inflated_obstacles
from science.mission.rover.route_metrics import compute_route_metrics_and_profile
from science.mission.rover.segment_validation import smooth_waypoints_safely, validate_route_segments
from science.mission.rover.traversability import (
    TRAV_INFLATED_OBSTACLE,
    TRAV_OUTSIDE_OBSERVED,
    TRAV_ROUGHNESS_EXCEEDED,
    TRAV_SLOPE_EXCEEDED,
    TRAV_TERRAIN_MISSING,
    TRAV_UNKNOWN_BLOCKED,
    build_rover_traversability,
)

ROVER_ENGINE_VERSION = "06C-v2"


def _resolve_effective_profile(
    profile: RoverProfile,
    *,
    allow_exploratory_mapped_only: bool,
) -> RoverProfile:
    """In Exploratory mode, allow conditional routing over observed coverage without DEM and penalize UNKNOWN instead of blocking."""
    if not allow_exploratory_mapped_only:
        return profile
    return replace(
        profile,
        require_terrain_evidence=False,
        require_g1_validated_detector=False,
        unknown_terrain_policy="PENALIZED_EXPLORATORY",
    )


def _find_nearest_reachable_alternative(
    start_cell: tuple[int, int] | None,
    end_xy_m: tuple[float, float],
    trav: Any,
    evidence: MissionEvidenceBundle,
) -> dict[str, Any] | None:
    """Run BFS from start_cell over traversable_mask to suggest the nearest reachable cell to requested destination."""
    if start_cell is None:
        return None
    sc, sr = start_cell
    h, w = trav.traversable_mask.shape
    if not (0 <= sr < h and 0 <= sc < w) or not trav.traversable_mask[sr, sc]:
        return None

    visited = set([(sr, sc)])
    q: deque[tuple[int, int]] = deque([(sr, sc)])
    best_cell: tuple[int, int] | None = None
    best_dist = float("inf")
    max_visit = 120_000

    while q and len(visited) < max_visit:
        r, c = q.popleft()
        xm, ym = evidence.grid.transform.forward(c + 0.5, r + 0.5)
        d = math.hypot(xm - end_xy_m[0], ym - end_xy_m[1])
        if d < best_dist:
            best_dist = d
            best_cell = (r, c)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and (nr, nc) not in visited and trav.traversable_mask[nr, nc]:
                visited.add((nr, nc))
                q.append((nr, nc))

    if best_cell is None:
        return None
    br, bc = best_cell
    ax, ay = evidence.grid.transform.forward(bc + 0.5, br + 0.5)
    apx = evidence.metric_to_pixel(ax, ay)
    return {
        "px": [round(apx[0], 2), round(apx[1], 2)],
        "xy_m": [round(ax, 4), round(ay, 4)],
        "distance_from_requested_m": round(best_dist, 3),
    }


def build_rover_cache_key(
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    start_xy_m: tuple[float, float],
    end_xy_m: tuple[float, float],
    allow_exploratory_mapped_only: bool,
) -> str:
    payload = {
        "engine_version": ROVER_ENGINE_VERSION,
        "evidence_digest": evidence.evidence_digest,
        "profile_digest": profile.canonical_digest(),
        "start": [round(start_xy_m[0], 3), round(start_xy_m[1], 3)],
        "end": [round(end_xy_m[0], 3), round(end_xy_m[1], 3)],
        "exploratory": allow_exploratory_mapped_only,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]


class RoverPathfinderEngine:
    """Versioned Stage 06C rover traversability & A* pathfinder with strict abstention."""

    def __init__(self) -> None:
        self._cache: dict[str, RoverRouteResult] = {}

    def plan_route_from_evidence(
        self,
        profile: RoverProfile,
        evidence: MissionEvidenceBundle,
        *,
        start_xy_m: tuple[float, float],
        end_xy_m: tuple[float, float],
        allow_exploratory_mapped_only: bool = False,
        cancel_token: Any | None = None,
        force_recompute: bool = False,
    ) -> RoverRouteResult:
        t0 = time.perf_counter()
        if not all(math.isfinite(v) for v in (*start_xy_m, *end_xy_m)):
            raise ValueError(f"Non-finite start/end coordinates: {start_xy_m} -> {end_xy_m}")

        cache_key = build_rover_cache_key(profile, evidence, start_xy_m, end_xy_m, allow_exploratory_mapped_only)
        if not force_recompute and cache_key in self._cache:
            cached = self._cache[cache_key]
            return RoverRouteResult(
                **{
                    **cached.to_dict(),
                    "cache_hit": True,
                    "start_xy_m": cached.start_xy_m,
                    "end_xy_m": cached.end_xy_m,
                    "start_px": cached.start_px,
                    "end_px": cached.end_px,
                    "start_lon_lat_deg": cached.start_lon_lat_deg,
                    "end_lon_lat_deg": cached.end_lon_lat_deg,
                    "segment_checks": cached.segment_checks,
                    "reason_codes": cached.reason_codes,
                    "scientific_limitations": cached.scientific_limitations,
                }
            )

        start_px = evidence.metric_to_pixel(start_xy_m[0], start_xy_m[1])
        end_px = evidence.metric_to_pixel(end_xy_m[0], end_xy_m[1])
        start_ll = evidence.metric_to_lonlat(start_xy_m[0], start_xy_m[1])
        end_ll = evidence.metric_to_lonlat(end_xy_m[0], end_xy_m[1])
        straight_d = round(math.hypot(end_xy_m[0] - start_xy_m[0], end_xy_m[1] - start_xy_m[1]), 4)

        gate_ok, blocking, limitations = assess_rover_mission_gate(
            profile, evidence, allow_exploratory_mapped_only=allow_exploratory_mapped_only
        )
        eff_profile = _resolve_effective_profile(
            profile, allow_exploratory_mapped_only=allow_exploratory_mapped_only
        )

        # Build traversability grid cleanly so we always expose grid diagnostics & exact endpoint block reasons
        t_inf0 = time.perf_counter()
        inflated = build_inflated_obstacles(eff_profile, evidence)
        trav = build_rover_traversability(eff_profile, evidence, inflated)
        cost_surface = build_rover_cost_surface(eff_profile, evidence, inflated, trav)
        grid_build_ms = round((time.perf_counter() - t_inf0) * 1000.0, 3)

        trav_meta = {
            "grid_width": evidence.grid.width,
            "grid_height": evidence.grid.height,
            "cell_size_m": evidence.grid.cell_size_x_m,
            "inflation_radius_m": inflated.inflation_radius_m,
            "traversable_fraction": trav.traversable_fraction,
            "blocked_fraction": trav.blocked_fraction,
            "unknown_blocked_cells": trav.unknown_blocked_cells,
            "obstacle_blocked_cells": trav.obstacle_blocked_cells,
            "slope_blocked_cells": trav.slope_blocked_cells,
            "unknown_terrain_policy": eff_profile.unknown_terrain_policy,
            "navigation_mode": "exploratory" if allow_exploratory_mapped_only else "strict_scientific",
        }

        def _abstain(
            status: str,
            reasons: list[str],
            explanation: str,
            expanded_nodes: int = 0,
            suggested_alt: dict[str, Any] | None = None,
        ) -> RoverRouteResult:
            diag: dict[str, Any] = {
                "grid_build_ms": grid_build_ms,
                "total_runtime_ms": round((time.perf_counter() - t0) * 1000.0, 3),
                "navigation_mode": "exploratory" if allow_exploratory_mapped_only else "strict_scientific",
                "terrain_evidence_used": bool(evidence.terrain_available),
                "obstacles_avoided_count": 0,
            }
            if suggested_alt is not None:
                diag["suggested_alternative"] = suggested_alt
            out = RoverRouteResult(
                result_id=f"rov_{uuid.uuid4().hex[:12]}",
                analysis_id=evidence.analysis_id,
                revision_id=evidence.revision_id,
                hazard_version=evidence.hazard_version,
                mission_cache_key=cache_key,
                cache_hit=False,
                ai_inference_reexecuted=False,
                status=status,  # type: ignore[arg-type]
                feasible=False,
                rover_profile=eff_profile.to_dict(),
                start_xy_m=(round(start_xy_m[0], 4), round(start_xy_m[1], 4)),
                end_xy_m=(round(end_xy_m[0], 4), round(end_xy_m[1], 4)),
                start_px=(round(start_px[0], 2), round(start_px[1], 2)),
                end_px=(round(end_px[0], 2), round(end_px[1], 2)),
                start_lon_lat_deg=start_ll,
                end_lon_lat_deg=end_ll,
                waypoints_projected_m=[],
                waypoints_px=[],
                waypoints_lon_lat_deg=None,
                elevation_profile_m=[],
                route_length_m=None,
                straight_line_distance_m=straight_d,
                total_route_cost=None,
                min_mapped_obstacle_clearance_m=None,
                slope_mean_deg=None,
                slope_max_deg=None,
                roughness_max_m=None,
                unknown_exposure_fraction=None,
                observed_coverage_fraction=evidence.observed_coverage_fraction,
                expanded_grid_nodes=expanded_nodes,
                segment_checks=(),
                reason_codes=tuple(reasons),
                explanation=explanation,
                scientific_limitations=limitations,
                diagnostics=diag,
                coordinate_system_mode=evidence.grid.coordinate_system_mode,
                crs_id=evidence.grid.crs.crs_id if evidence.grid.crs else None,
                traversability_grid_meta=trav_meta,
                provenance={
                    "model_id": evidence.model_id,
                    "checkpoint_sha256": evidence.checkpoint_sha256,
                    "evidence_digest": evidence.evidence_digest,
                    "engine_version": ROVER_ENGINE_VERSION,
                },
                is_traversability_guaranteed=False,
                created_utc=datetime.now(timezone.utc).isoformat(),
            )
            self._cache[cache_key] = out
            return out

        if not gate_ok:
            st = "UNSUPPORTED" if any("MISSION_REQUIREMENTS_UNSUPPORTED" in b for b in blocking) else "EVIDENCE_LIMITED"
            return _abstain(st, [b.split(":")[0] for b in blocking], " ".join(blocking))

        s_cell = evidence.grid.projected_to_cell(start_xy_m[0], start_xy_m[1])
        e_cell = evidence.grid.projected_to_cell(end_xy_m[0], end_xy_m[1])
        endpoint_reasons: list[str] = []

        def _inspect_endpoint(cell: tuple[int, int] | None, tag: str) -> None:
            if cell is None:
                endpoint_reasons.append(f"{tag}_BLOCKED_OR_OUTSIDE")
                endpoint_reasons.append("OUTSIDE_OBSERVED_REGION")
                return
            cc, rr = cell
            if not trav.traversable_mask[rr, cc]:
                code = int(trav.state_code_grid[rr, cc])
                endpoint_reasons.append(f"{tag}_BLOCKED_OR_OUTSIDE")
                if code == TRAV_UNKNOWN_BLOCKED:
                    endpoint_reasons.append(f"{tag}_IN_UNKNOWN_TERRAIN")
                elif code == TRAV_OUTSIDE_OBSERVED:
                    endpoint_reasons.append("OUTSIDE_OBSERVED_REGION")
                elif code == TRAV_INFLATED_OBSTACLE:
                    endpoint_reasons.append("MAPPED_OBSTACLE_INTERSECTION")
                elif code == TRAV_SLOPE_EXCEEDED:
                    endpoint_reasons.append("SLOPE_LIMIT_EXCEEDED")
                elif code == TRAV_ROUGHNESS_EXCEEDED:
                    endpoint_reasons.append("ROUGHNESS_LIMIT_EXCEEDED")
                elif code == TRAV_TERRAIN_MISSING:
                    endpoint_reasons.append("REQUIRED_TERRAIN_UNAVAILABLE")

        _inspect_endpoint(s_cell, "START")
        _inspect_endpoint(e_cell, "END")
        if endpoint_reasons:
            uniq = tuple(dict.fromkeys(endpoint_reasons))
            alt = (
                _find_nearest_reachable_alternative(s_cell, end_xy_m, trav, evidence)
                if "END_BLOCKED_OR_OUTSIDE" in uniq
                else None
            )
            return _abstain(
                "UNAVAILABLE",
                list(uniq),
                f"ABSTENTION: Requested start or destination violates traversability constraints ({', '.join(uniq)}); endpoints were NOT silently snapped.",
                suggested_alt=alt,
            )

        assert s_cell is not None and e_cell is not None
        astar_res = run_astar_on_grid(
            trav,
            cost_surface,
            start_rc=(s_cell[1], s_cell[0]),
            goal_rc=(e_cell[1], e_cell[0]),
            cell_size_x_m=abs(evidence.grid.cell_size_x_m),
            cell_size_y_m=abs(evidence.grid.cell_size_y_m),
            connectivity=int(eff_profile.connectivity),
            cancel_token=cancel_token,
        )
        if not astar_res.found:
            alt = _find_nearest_reachable_alternative(s_cell, end_xy_m, trav, evidence)
            return _abstain(
                "UNAVAILABLE",
                ["DISCONNECTED_TRAVERSABILITY_GRAPH"],
                f"ABSTENTION: No traversable path connects start and destination ({astar_res.termination_reason}, expanded {astar_res.expanded_nodes} nodes).",
                expanded_nodes=astar_res.expanded_nodes,
                suggested_alt=alt,
            )

        # Convert grid cell centers to continuous `(x_m, y_m)` preserving exact start & end coordinates ONLY if segments pass exact check
        raw_waypoints = [
            evidence.grid.transform.forward(col + 0.5, row + 0.5)
            for row, col in astar_res.cell_path
        ]
        # Replace exact start/end center with caller's continuous point ONLY if continuous sub-cell segment passes exact check
        candidate_wps = [start_xy_m] + raw_waypoints[1:-1] + [end_xy_m] if len(raw_waypoints) >= 2 else [start_xy_m, end_xy_m]
        _, pre_smooth_ok = validate_route_segments(candidate_wps, eff_profile, evidence, inflated)
        if not pre_smooth_ok:
            candidate_wps = raw_waypoints

        smoothed_wps = smooth_waypoints_safely(candidate_wps, eff_profile, evidence, inflated)
        t_val0 = time.perf_counter()
        seg_checks, seg_ok = validate_route_segments(smoothed_wps, eff_profile, evidence, inflated)
        seg_val_ms = round((time.perf_counter() - t_val0) * 1000.0, 3)

        if not seg_ok:
            # Fall back cleanly to unsmoothed continuous waypoints if string-pull chord hit boundary
            smoothed_wps = raw_waypoints
            seg_checks, seg_ok = validate_route_segments(smoothed_wps, eff_profile, evidence, inflated)
            if not seg_ok:
                bad_codes = sorted({rc for sc in seg_checks if not sc.valid for rc in sc.reason_codes})
                alt = _find_nearest_reachable_alternative(s_cell, end_xy_m, trav, evidence)
                return _abstain(
                    "UNAVAILABLE",
                    bad_codes or ["SEGMENT_OBSTACLE_CROSSING"],
                    f"ABSTENTION: Continuous route segment validation rejected A* grid path ({', '.join(bad_codes)}).",
                    expanded_nodes=astar_res.expanded_nodes,
                    suggested_alt=alt,
                )

        metrics = compute_route_metrics_and_profile(smoothed_wps, evidence)
        obstacles_avoided_count = 0
        if evidence.obstacle_tree is not None and evidence.mapped_obstacle_polys_m:
            corridor = LineString([start_xy_m, end_xy_m]).buffer(inflated.inflation_radius_m + 3.0)
            obstacles_avoided_count = len(evidence.obstacle_tree.query(corridor))

        wps_m = [[round(x, 4), round(y, 4)] for x, y in smoothed_wps]
        wps_px = [list(round(v, 2) for v in evidence.metric_to_pixel(x, y)) for x, y in smoothed_wps]
        wps_ll: list[list[float]] | None = None
        if evidence.grid.coordinate_system_mode == "lunar_georeferenced":
            wps_ll = []
            for x, y in smoothed_wps:
                ll = evidence.metric_to_lonlat(x, y)
                wps_ll.append([ll[0], ll[1]] if ll else [0.0, 0.0])

        status = (
            "EVIDENCE_LIMITED"
            if (allow_exploratory_mapped_only and (not evidence.g1_validated or not evidence.terrain_available))
            else "FEASIBLE_UNDER_MAPPED_CONSTRAINTS"
        )
        expl = (
            f"A* path found across {len(wps_m)} waypoints ({metrics['route_length_m']:.2f} m; straight {straight_d:.2f} m), "
            f"expanding {astar_res.expanded_nodes} grid nodes with {metrics['min_mapped_obstacle_clearance_m']} m mapped obstacle clearance"
            + (f"; max DEM slope {metrics['slope_max_deg']} deg." if metrics["slope_max_deg"] is not None else "; exploratory mapped-only (no DEM slope).")
        )

        out = RoverRouteResult(
            result_id=f"rov_{uuid.uuid4().hex[:12]}",
            analysis_id=evidence.analysis_id,
            revision_id=evidence.revision_id,
            hazard_version=evidence.hazard_version,
            mission_cache_key=cache_key,
            cache_hit=False,
            ai_inference_reexecuted=False,
            status=status,  # type: ignore[arg-type]
            feasible=True,
            rover_profile=eff_profile.to_dict(),
            start_xy_m=(round(start_xy_m[0], 4), round(start_xy_m[1], 4)),
            end_xy_m=(round(end_xy_m[0], 4), round(end_xy_m[1], 4)),
            start_px=(round(start_px[0], 2), round(start_px[1], 2)),
            end_px=(round(end_px[0], 2), round(end_px[1], 2)),
            start_lon_lat_deg=start_ll,
            end_lon_lat_deg=end_ll,
            waypoints_projected_m=wps_m,
            waypoints_px=wps_px,
            waypoints_lon_lat_deg=wps_ll,
            elevation_profile_m=metrics["elevation_profile_m"],
            route_length_m=metrics["route_length_m"],
            straight_line_distance_m=straight_d,
            total_route_cost=round(float(astar_res.total_cost or 0.0), 4),
            min_mapped_obstacle_clearance_m=metrics["min_mapped_obstacle_clearance_m"],
            slope_mean_deg=metrics["slope_mean_deg"],
            slope_max_deg=metrics["slope_max_deg"],
            roughness_max_m=metrics["roughness_max_m"],
            unknown_exposure_fraction=metrics["unknown_exposure_fraction"],
            observed_coverage_fraction=metrics["observed_coverage_fraction"],
            expanded_grid_nodes=astar_res.expanded_nodes,
            segment_checks=tuple(seg_checks),
            reason_codes=(),
            explanation=expl,
            scientific_limitations=limitations
            + ("Candidate route satisfies mapped constraints only; does NOT guarantee wheel-scale physical traversability.",),
            diagnostics={
                "grid_build_ms": grid_build_ms,
                "astar_runtime_ms": astar_res.runtime_ms,
                "segment_validation_ms": seg_val_ms,
                "total_runtime_ms": round((time.perf_counter() - t0) * 1000.0, 3),
                "raw_grid_nodes": len(astar_res.cell_path),
                "smoothed_waypoints": len(wps_m),
                "obstacles_avoided_count": obstacles_avoided_count,
                "navigation_mode": "exploratory" if allow_exploratory_mapped_only else "strict_scientific",
                "terrain_evidence_used": bool(evidence.terrain_available),
            },
            coordinate_system_mode=evidence.grid.coordinate_system_mode,
            crs_id=evidence.grid.crs.crs_id if evidence.grid.crs else None,
            traversability_grid_meta=trav_meta,
            provenance={
                "model_id": evidence.model_id,
                "checkpoint_sha256": evidence.checkpoint_sha256,
                "evidence_digest": evidence.evidence_digest,
                "engine_version": ROVER_ENGINE_VERSION,
            },
            is_traversability_guaranteed=False,
            created_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._cache[cache_key] = out
        return out

    def plan_route_from_session(
        self,
        session: Any,
        profile: RoverProfile,
        *,
        start_xy_m: tuple[float, float],
        end_xy_m: tuple[float, float],
        allow_exploratory_mapped_only: bool = False,
        cancel_token: Any | None = None,
        force_recompute: bool = False,
    ) -> RoverRouteResult:
        evidence = assemble_mission_evidence_from_session(
            session, min_hazardous_obstacle_m=profile.min_hazardous_obstacle_m
        )
        return self.plan_route_from_evidence(
            profile,
            evidence,
            start_xy_m=start_xy_m,
            end_xy_m=end_xy_m,
            allow_exploratory_mapped_only=allow_exploratory_mapped_only,
            cancel_token=cancel_token,
            force_recompute=force_recompute,
        )
