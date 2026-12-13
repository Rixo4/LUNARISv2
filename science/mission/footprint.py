"""Exact STRtree footprint collision, unknown overlap & terrain constraint verification (Tasks 06, 07, 09)."""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.prepared import prep

from science.mission.contracts import CandidateConstraintEvaluation, TerrainSampleStats
from science.mission.evidence import MissionEvidenceBundle
from science.mission.geometry import SpacecraftPoseGeometry, build_pose_envelopes, build_spacecraft_geometry
from science.mission.profiles import SpacecraftProfile

_PREPARED_OBS_CACHE: dict[int, tuple[object, object]] = {}

# Strict numerical tolerance for exact boundary contact classification (meters / sq meters)
CONTACT_DISTANCE_TOL_M = 1e-6


def sample_footprint_terrain_stats(
    geom: Polygon,
    evidence: MissionEvidenceBundle,
) -> TerrainSampleStats:
    """Sample elevation, slope, and roughness strictly on DEM grid cells overlapped by `geom`."""
    grid = evidence.grid
    if not evidence.terrain_available:
        return TerrainSampleStats(
            terrain_available=False,
            elevation_min_m=None,
            elevation_max_m=None,
            elevation_range_m=None,
            slope_mean_deg=None,
            slope_max_deg=None,
            roughness_max_m=None,
            valid_terrain_fraction=0.0,
            dem_native_gsd_m=grid.native_dem_gsd_m,
        )

    minx, miny, maxx, maxy = geom.bounds
    c0_f, r0_f = grid.transform.inverse(minx, maxy, offset="corner")
    c1_f, r1_f = grid.transform.inverse(maxx, miny, offset="corner")
    c_min = max(0, min(int(math.floor(c0_f)), int(math.floor(c1_f))))
    c_max = min(grid.width - 1, max(int(math.ceil(c0_f)), int(math.ceil(c1_f))))
    r_min = max(0, min(int(math.floor(r0_f)), int(math.floor(r1_f))))
    r_max = min(grid.height - 1, max(int(math.ceil(r0_f)), int(math.ceil(r1_f))))

    if c_max < c_min or r_max < r_min:
        return TerrainSampleStats(
            terrain_available=False,
            elevation_min_m=None,
            elevation_max_m=None,
            elevation_range_m=None,
            slope_mean_deg=None,
            slope_max_deg=None,
            roughness_max_m=None,
            valid_terrain_fraction=0.0,
            dem_native_gsd_m=grid.native_dem_gsd_m,
        )

    pad_geom = geom.buffer(0.5 * math.hypot(grid.cell_size_x_m, grid.cell_size_y_m))
    from shapely import contains_xy

    cc = np.arange(c_min, c_max + 1, dtype=np.float64) + 0.5
    rr = np.arange(r_min, r_max + 1, dtype=np.float64) + 0.5
    cm, rm = np.meshgrid(cc, rr)
    xm = grid.transform.a * cm + grid.transform.b * rm + grid.transform.c
    ym = grid.transform.d * cm + grid.transform.e * rm + grid.transform.f
    inside = contains_xy(pad_geom.buffer(1e-7, quad_segs=4), xm, ym)

    total_cells = int(np.count_nonzero(inside))
    if total_cells == 0:
        return TerrainSampleStats(
            terrain_available=False,
            elevation_min_m=None,
            elevation_max_m=None,
            elevation_range_m=None,
            slope_mean_deg=None,
            slope_max_deg=None,
            roughness_max_m=None,
            valid_terrain_fraction=0.0,
            dem_native_gsd_m=grid.native_dem_gsd_m,
        )

    sub_valid = evidence.terrain_valid_mask[r_min : r_max + 1, c_min : c_max + 1] & inside
    valid_cells = int(np.count_nonzero(sub_valid))
    if valid_cells == 0:
        return TerrainSampleStats(
            terrain_available=False,
            elevation_min_m=None,
            elevation_max_m=None,
            elevation_range_m=None,
            slope_mean_deg=None,
            slope_max_deg=None,
            roughness_max_m=None,
            valid_terrain_fraction=0.0,
            dem_native_gsd_m=grid.native_dem_gsd_m,
        )

    s_sub = evidence.slope_deg[r_min : r_max + 1, c_min : c_max + 1][sub_valid]
    e_sub = evidence.elevation_m[r_min : r_max + 1, c_min : c_max + 1][sub_valid]
    r_sub = evidence.roughness_m[r_min : r_max + 1, c_min : c_max + 1][sub_valid]
    s_fin = s_sub[np.isfinite(s_sub)]
    e_fin = e_sub[np.isfinite(e_sub)]
    r_fin = r_sub[np.isfinite(r_sub)]

    val_frac = valid_cells / float(total_cells)
    e_min = round(float(np.min(e_fin)), 3) if e_fin.size else None
    e_max = round(float(np.max(e_fin)), 3) if e_fin.size else None
    return TerrainSampleStats(
        terrain_available=True,
        elevation_min_m=e_min,
        elevation_max_m=e_max,
        elevation_range_m=round(e_max - e_min, 3) if (e_min is not None and e_max is not None) else None,
        slope_mean_deg=round(float(np.mean(s_fin)), 3) if s_fin.size else None,
        slope_max_deg=round(float(np.max(s_fin)), 3) if s_fin.size else None,
        roughness_max_m=round(float(np.max(r_fin)), 3) if r_fin.size else None,
        valid_terrain_fraction=round(val_frac, 4),
        dem_native_gsd_m=grid.native_dem_gsd_m,
    )


def evaluate_footprint_constraints(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    x_m: float,
    y_m: float,
    theta_deg: float,
    *,
    candidate_id: str | None = None,
    pose_geom: SpacecraftPoseGeometry | None = None,
) -> CandidateConstraintEvaluation:
    """Exact STRtree & terrain evaluation of one candidate pose `(x_m, y_m, theta_deg)`."""
    if pose_geom is not None:
        nominal_union = pose_geom.nominal_union_m
        buf = pose_geom.buffered_envelope_m
        feet_world = pose_geom.foot_polygons_m
        rot_feet = None
    else:
        _, nominal_union, buf, rot_feet = build_pose_envelopes(profile, x_m, y_m, theta_deg)
        feet_world = None
    cid = candidate_id or f"cand_{x_m:.2f}_{y_m:.2f}_{theta_deg:.1f}"

    nom_area = max(1e-9, float(nominal_union.area))
    buf_area = max(1e-9, float(buf.area))

    reasons: list[str] = []

    # 1. Exact mapped obstacle collisions & horizontal clearance
    mapped_overlap_m2 = 0.0
    nearest_obs_id: str | None = None
    min_nom_clear = float("inf")
    min_buf_clear = float("inf")
    foot_hits: list[str] = []
    boundary_contact = False

    if evidence.obstacle_tree is not None and evidence.mapped_obstacle_polys_m:
        # Nearest obstacle strictly to nominal footprint union (body + feet)
        nearest_idx = int(evidence.obstacle_tree.nearest(nominal_union))
        nearest_obs = evidence.mapped_obstacle_polys_m[nearest_idx]
        nearest_obs_id = evidence.mapped_obstacle_ids[nearest_idx]
        min_nom_clear = float(nominal_union.distance(nearest_obs))
        min_buf_clear = float(buf.distance(nearest_obs))

        hit_indices = evidence.obstacle_tree.query(buf)
        for idx_raw in hit_indices:
            idx = int(idx_raw)
            obs_poly = evidence.mapped_obstacle_polys_m[idx]
            d_nom = float(nominal_union.distance(obs_poly))
            d_buf = float(buf.distance(obs_poly))
            min_nom_clear = min(min_nom_clear, d_nom)
            min_buf_clear = min(min_buf_clear, d_buf)

            # Check nominal body/feet contact or overlap
            if nominal_union.intersects(obs_poly) or d_nom <= CONTACT_DISTANCE_TOL_M:
                inter_area = float(nominal_union.intersection(obs_poly).area)
                mapped_overlap_m2 += inter_area
                if inter_area <= CONTACT_DISTANCE_TOL_M:
                    boundary_contact = True
                if "MAPPED_OBSTACLE_INTERSECTION" not in reasons:
                    reasons.append("MAPPED_OBSTACLE_INTERSECTION")

                if feet_world is None and rot_feet is not None:
                    offset = np.array([x_m, y_m], dtype=np.float64)
                    feet_world = tuple((fid, shapely.transform(rf, lambda coords: coords + offset)) for fid, rf in rot_feet)
                for fid, fpoly in (feet_world or ()):
                    if fpoly.intersects(obs_poly) or float(fpoly.distance(obs_poly)) <= CONTACT_DISTANCE_TOL_M:
                        foot_hits.append(fid)
                        if "LANDING_FOOT_INTERSECTION" not in reasons:
                            reasons.append("LANDING_FOOT_INTERSECTION")

            # Check horizontal clearance buffer contact/overlap (boundary contact is conservatively rejected)
            if buf.intersects(obs_poly) or d_buf <= CONTACT_DISTANCE_TOL_M:
                if "INSUFFICIENT_HORIZONTAL_CLEARANCE" not in reasons:
                    reasons.append("INSUFFICIENT_HORIZONTAL_CLEARANCE")
                if float(buf.intersection(obs_poly).area) <= CONTACT_DISTANCE_TOL_M:
                    boundary_contact = True
    else:
        min_nom_clear = 999999.0
        min_buf_clear = 999999.0

    mapped_exposure_frac = min(1.0, mapped_overlap_m2 / nom_area)

    # 2. Exact observed region boundary check (using cached prepared geometry)
    obs_geom = evidence.observed_region_poly_m
    if obs_geom.is_empty:
        outside_area_m2 = buf_area
        obs_cov_frac = 0.0
    else:
        obs_key = id(obs_geom)
        cached_prep = _PREPARED_OBS_CACHE.get(obs_key)
        if cached_prep is None or cached_prep[0] is not obs_geom:
            if len(_PREPARED_OBS_CACHE) > 64:
                _PREPARED_OBS_CACHE.clear()
            prep_geom = prep(obs_geom)
            _PREPARED_OBS_CACHE[obs_key] = (obs_geom, prep_geom)
        else:
            prep_geom = cached_prep[1]

        if prep_geom.covers(buf):
            outside_area_m2 = 0.0
            obs_cov_frac = 1.0
        else:
            covered_area = float(buf.intersection(obs_geom).area)
            outside_area_m2 = max(0.0, buf_area - covered_area)
            obs_cov_frac = max(0.0, min(1.0, covered_area / buf_area))

    obs_boundary_ok = outside_area_m2 <= 1e-4 and obs_cov_frac >= (profile.min_observation_coverage_fraction - 1e-6)
    if not obs_boundary_ok:
        reasons.append("OUTSIDE_OBSERVED_REGION")

    # 3. Unknown terrain intersection via STRtree over disjoint row-run rectangles
    unk_overlap_m2 = 0.0
    if evidence.unknown_tree is not None and evidence.unknown_polys_m:
        u_hits = evidence.unknown_tree.query(buf)
        for uidx in u_hits:
            upoly = evidence.unknown_polys_m[int(uidx)]
            if buf.intersects(upoly):
                area_i = float(buf.intersection(upoly).area)
                unk_overlap_m2 += area_i
                if area_i <= CONTACT_DISTANCE_TOL_M:
                    boundary_contact = True
    unk_frac = min(1.0, unk_overlap_m2 / buf_area)
    unknown_ok = (unk_frac <= profile.max_unknown_exposure_fraction + 1e-9) and not (
        profile.max_unknown_exposure_fraction == 0.0 and boundary_contact and unk_overlap_m2 > 0
    )
    if unk_frac > profile.max_unknown_exposure_fraction + 1e-9:
        reasons.append("UNKNOWN_TERRAIN_INTERSECTION")

    # 4. Terrain constraints across complete buffered footprint (NEVER 0 on NaN)
    t_stats = sample_footprint_terrain_stats(buf, evidence)
    terrain_ok = True
    slope_ok = True
    rough_ok = True

    if profile.require_terrain_evidence and (not t_stats.terrain_available or t_stats.valid_terrain_fraction < 0.95):
        terrain_ok = False
        reasons.append("REQUIRED_TERRAIN_UNAVAILABLE")

    if t_stats.slope_max_deg is not None and t_stats.slope_max_deg > profile.max_slope_deg + 1e-9:
        slope_ok = False
        reasons.append("SLOPE_LIMIT_EXCEEDED")

    if (
        profile.max_roughness_m is not None
        and t_stats.roughness_max_m is not None
        and t_stats.roughness_max_m > profile.max_roughness_m + 1e-9
    ):
        rough_ok = False
        reasons.append("ROUGHNESS_LIMIT_EXCEEDED")

    mapped_ok = (
        mapped_exposure_frac <= profile.max_mapped_exposure_fraction + 1e-9
        and "INSUFFICIENT_HORIZONTAL_CLEARANCE" not in reasons
        and "MAPPED_OBSTACLE_INTERSECTION" not in reasons
        and "LANDING_FOOT_INTERSECTION" not in reasons
    )

    checks = {
        "mapped_obstacle_clearance": mapped_ok,
        "observed_region_containment": obs_boundary_ok,
        "unknown_terrain_limit": unknown_ok,
        "terrain_evidence_available": terrain_ok,
        "slope_within_limit": slope_ok,
        "roughness_within_limit": rough_ok,
    }
    feasible = all(checks.values())

    return CandidateConstraintEvaluation(
        candidate_id=cid,
        x_m=round(float(x_m), 4),
        y_m=round(float(y_m), 4),
        theta_deg=round(float(theta_deg % 360.0), 3),
        feasible=feasible,
        reason_codes=tuple(reasons),
        nearest_obstacle_id=nearest_obs_id,
        nominal_clearance_m=round(float(min_nom_clear), 4) if math.isfinite(min_nom_clear) else 999999.0,
        buffered_clearance_m=round(float(min_buf_clear), 4) if math.isfinite(min_buf_clear) else 999999.0,
        footprint_area_m2=round(float(nominal_union.area), 4),
        buffered_area_m2=round(float(buf.area), 4),
        mapped_obstacle_intersection_m2=round(mapped_overlap_m2, 4),
        mapped_obstacle_exposure_fraction=round(mapped_exposure_frac, 6),
        foot_intersections=tuple(sorted(set(foot_hits))),
        outside_observed_area_m2=round(outside_area_m2, 4),
        observed_coverage_fraction=round(obs_cov_frac, 4),
        unknown_intersection_m2=round(unk_overlap_m2, 4),
        unknown_exposure_fraction=round(unk_frac, 6),
        terrain_stats=t_stats,
        boundary_contact_violation=boundary_contact,
        constraint_checks=checks,
    )
